"""
AI Service Layer
-----------------
This module contains all prompt engineering and LLM calls used by the
Contract & Legal Document Risk Analyzer. It calls Google's Gemini API
directly over REST (rather than through the google-genai SDK), since some
newer-format Google API keys ("AQ." prefix) are not yet reliably supported
by every version of the SDK, while the raw REST endpoint accepts them fine.

Design notes:
- We ask the model to return STRICT JSON (Gemini's JSON response mode)
  so the backend can parse it reliably.
- Long documents are truncated to stay within a safe context budget; for a
  production system you would add chunk-and-merge logic or a vector store
  (see README -> "Scaling to very long documents").
- Every risk includes a confidence_score (0-1) and a human-readable
  explanation, satisfying the "Explainable AI Outputs" requirement.
"""
import json
import re
import requests
from backend.config import GOOGLE_API_KEY, GEMINI_MODEL

MAX_CHARS = 60000  # keep prompt within a safe context budget
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _truncate(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    head = text[: int(MAX_CHARS * 0.7)]
    tail = text[-int(MAX_CHARS * 0.3):]
    return head + "\n\n...[document truncated for length]...\n\n" + tail


def _extract_json(raw: str) -> dict:
    """Gemini is instructed to return pure JSON, but we defensively strip
    markdown code fences if present."""
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _call_gemini(system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> str:
    """Low-level call to the Gemini REST API. Raises a RuntimeError with a
    readable message on failure."""
    if not GOOGLE_API_KEY:
        raise RuntimeError(
            "GOOGLE_API_KEY is not set. Add it to your .env file. "
            "Get a free key from https://aistudio.google.com/apikey"
        )

    url = GEMINI_ENDPOINT.format(model=GEMINI_MODEL)
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }

    resp = requests.post(
        url,
        params={"key": GOOGLE_API_KEY},
        json=payload,
        timeout=90,
    )

    if resp.status_code != 200:
        raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text}")

    data = resp.json()
    try:
        candidates = data["candidates"]
        parts = candidates[0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError) as e:
        raise RuntimeError(f"Unexpected Gemini response format: {data}") from e


ANALYSIS_SYSTEM_PROMPT = """You are an expert legal contract analyst AI embedded in a \
document risk-analysis product. You read contracts and legal documents and extract \
structured information, detect risks, and produce plain-English summaries for business \
users who are not lawyers. You are precise, conservative about claims you cannot support \
from the text, and you always explain WHY something is flagged as a risk. \
You must respond with STRICT, VALID JSON ONLY — no prose before or after, no markdown \
code fences."""

ANALYSIS_USER_TEMPLATE = """Analyze the following legal/contract document and return a JSON \
object with EXACTLY this structure (use null or empty list/string where information is \
genuinely not present in the document — do not invent facts):

{{
  "contract_type": "string",
  "parties": ["Party A", "Party B"],
  "effective_date": "string or null",
  "expiry_date": "string or null",
  "payment_terms": "string summary or null",
  "renewal_clause": "string summary or null",
  "confidentiality_clause": "string summary or null",
  "termination_clause": "string summary or null",
  "responsibilities": "string summary of each party's obligations",
  "executive_summary": "2-4 sentence plain-English summary of the whole document",
  "key_obligations": ["obligation 1", "obligation 2"],
  "important_dates": ["date/event 1", "date/event 2"],
  "recommended_actions": ["action 1", "action 2"],
  "risk_score": 0,
  "risks": [
    {{
      "risk_type": "missing_clause | high_risk | ambiguous | payment | red_flag",
      "title": "short risk title",
      "description": "what the issue is",
      "confidence_score": 0.0,
      "explanation": "why this is flagged, referencing the document",
      "severity": "low | medium | high"
    }}
  ]
}}

Scoring guidance:
- "risk_score" is an overall document risk score from 0 (very safe) to 100 (very risky),
  based on the number and severity of issues found.
- "confidence_score" per risk is between 0.0 and 1.0, reflecting how certain you are.
- Check specifically for: missing clauses (e.g. no termination clause, no confidentiality
  clause, no dispute resolution), high-risk conditions (e.g. unlimited liability, auto-renewal
  without notice, one-sided indemnification), ambiguous statements (vague obligations,
  undefined terms), unusual payment terms (unclear amounts, hidden fees, penalty clauses),
  and general legal red flags.

DOCUMENT:
\"\"\"
{document_text}
\"\"\"

Respond with ONLY the JSON object described above."""


def analyze_document(document_text: str) -> dict:
    """Runs the full contract analysis + risk detection + summarization pass."""
    text = _truncate(document_text)
    raw = _call_gemini(
        system_prompt=ANALYSIS_SYSTEM_PROMPT,
        user_prompt=ANALYSIS_USER_TEMPLATE.format(document_text=text),
        temperature=0.2,
        max_tokens=4000,
    )
    data = _extract_json(raw)

    data.setdefault("parties", [])
    data.setdefault("key_obligations", [])
    data.setdefault("important_dates", [])
    data.setdefault("recommended_actions", [])
    data.setdefault("risks", [])
    data.setdefault("risk_score", 0)
    return data


SEARCH_SYSTEM_PROMPT = """You are a legal document search assistant. Given a document and a \
natural-language question, answer ONLY using information present in the document. If the \
answer is not in the document, say so clearly. Also return the most relevant short excerpts \
(verbatim snippets, each under 300 characters) that support your answer. \
Respond with STRICT JSON ONLY: {"answer": "string", "relevant_excerpts": ["string", ...]}"""


def semantic_search(document_text: str, query: str) -> dict:
    """Natural-language question answering over a single document."""
    text = _truncate(document_text)
    prompt = f'DOCUMENT:\n"""\n{text}\n"""\n\nQUESTION: {query}\n\nRespond with ONLY the JSON object.'

    raw = _call_gemini(
        system_prompt=SEARCH_SYSTEM_PROMPT,
        user_prompt=prompt,
        temperature=0.1,
        max_tokens=1200,
    )
    data = _extract_json(raw)
    data.setdefault("relevant_excerpts", [])
    return data
