"""
Streamlit Frontend for the AI-Powered Contract & Legal Document Risk Analyzer.
Run with: streamlit run frontend/app.py
Requires the FastAPI backend to be running (default: http://localhost:8000).
"""
import os
import json
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="AI Contract Risk Analyzer", page_icon="⚖️", layout="wide")

# ---------------- Session State ----------------
if "token" not in st.session_state:
    st.session_state.token = None
if "user" not in st.session_state:
    st.session_state.user = None


def api_headers():
    return {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.token else {}


def safe_list(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else [value]
    except Exception:
        return [value]


# ---------------- Auth Screens ----------------
def login_register_screen():
    st.title("⚖️ AI Contract & Legal Document Risk Analyzer")
    st.caption("Teyzix Core Internship — Task AI-3")

    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login")
            if submitted:
                resp = requests.post(f"{API_URL}/auth/login", data={"username": username, "password": password})
                if resp.status_code == 200:
                    st.session_state.token = resp.json()["access_token"]
                    me = requests.get(f"{API_URL}/auth/me", headers=api_headers())
                    st.session_state.user = me.json()
                    st.rerun()
                else:
                    st.error(resp.json().get("detail", "Login failed"))

    with tab_register:
        with st.form("register_form"):
            username = st.text_input("Choose a username")
            email = st.text_input("Email")
            full_name = st.text_input("Full name (optional)")
            password = st.text_input("Choose a password", type="password")
            submitted = st.form_submit_button("Register")
            if submitted:
                resp = requests.post(f"{API_URL}/auth/register", json={
                    "username": username, "email": email, "full_name": full_name, "password": password
                })
                if resp.status_code == 200:
                    st.success("Registered! Please log in from the Login tab.")
                else:
                    st.error(resp.json().get("detail", "Registration failed"))


# ---------------- Main App Screens ----------------
def upload_and_analyze_tab():
    st.subheader("📤 Upload & Analyze a Document")
    uploaded = st.file_uploader("Upload a contract (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"])
    if uploaded and st.button("Upload"):
        files = {"file": (uploaded.name, uploaded.getvalue())}
        resp = requests.post(f"{API_URL}/documents/upload", files=files, headers=api_headers())
        if resp.status_code == 200:
            doc = resp.json()
            st.success(f"Uploaded: {doc['original_filename']} (ID: {doc['id']})")
            st.session_state["last_doc_id"] = doc["id"]
        else:
            st.error(resp.json().get("detail", "Upload failed"))

    st.divider()
    st.subheader("📄 Your Documents")
    resp = requests.get(f"{API_URL}/documents", headers=api_headers())
    if resp.status_code == 200:
        docs = resp.json()
        if not docs:
            st.info("No documents uploaded yet.")
        for doc in docs:
            with st.expander(f"#{doc['id']} — {doc['original_filename']} ({doc['status']})"):
                col1, col2, col3 = st.columns(3)
                if col1.button("Analyze", key=f"analyze_{doc['id']}"):
                    with st.spinner("Running AI analysis... this can take 10-30 seconds"):
                        r = requests.post(f"{API_URL}/documents/{doc['id']}/analyze", headers=api_headers())
                    if r.status_code == 200:
                        st.success("Analysis complete!")
                        st.session_state["view_doc_id"] = doc["id"]
                        st.rerun()
                    else:
                        st.error(r.json().get("detail", "Analysis failed"))
                if col2.button("View Analysis", key=f"view_{doc['id']}"):
                    st.session_state["view_doc_id"] = doc["id"]
                if col3.button("Ask a Question", key=f"ask_{doc['id']}"):
                    st.session_state["search_doc_id"] = doc["id"]


def render_analysis(doc_id):
    resp = requests.get(f"{API_URL}/documents/{doc_id}/analysis", headers=api_headers())
    if resp.status_code != 200:
        st.warning("This document hasn't been analyzed yet.")
        return
    a = resp.json()

    st.subheader(f"📊 Analysis — Document #{doc_id}")
    risk_score = a["risk_score"]
    color = "🟢" if risk_score < 30 else "🟡" if risk_score < 60 else "🔴"
    st.metric("Overall Risk Score", f"{risk_score:.0f} / 100", delta=None)
    st.write(f"{color} Risk level: {'Low' if risk_score < 30 else 'Medium' if risk_score < 60 else 'High'}")

    st.markdown(f"**Contract Type:** {a.get('contract_type') or 'N/A'}")
    st.markdown(f"**Parties:** {', '.join(safe_list(a.get('parties')))}")
    st.markdown(f"**Effective Date:** {a.get('effective_date') or 'N/A'}  |  **Expiry Date:** {a.get('expiry_date') or 'N/A'}")

    st.markdown("### Executive Summary")
    st.write(a.get("executive_summary") or "N/A")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### Key Obligations")
        for item in safe_list(a.get("key_obligations")):
            st.write(f"- {item}")
    with col2:
        st.markdown("### Recommended Actions")
        for item in safe_list(a.get("recommended_actions")):
            st.write(f"- {item}")

    st.markdown("### ⚠️ Detected Risks")
    for risk in a.get("risks", []):
        severity_icon = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(risk["severity"], "⚪")
        with st.container(border=True):
            st.markdown(f"{severity_icon} **{risk['title']}**  — confidence: {risk['confidence_score']:.0%}")
            st.write(f"**Issue:** {risk['description']}")
            st.write(f"**Why flagged:** {risk['explanation']}")

    st.divider()
    st.markdown("### 📥 Export Report")
    c1, c2 = st.columns(2)
    if c1.button("Download PDF Report"):
        r = requests.get(f"{API_URL}/documents/{doc_id}/report", params={"format": "pdf"}, headers=api_headers())
        st.download_button("Save PDF", r.content, file_name=f"risk_report_{doc_id}.pdf")
    if c2.button("Download DOCX Report"):
        r = requests.get(f"{API_URL}/documents/{doc_id}/report", params={"format": "docx"}, headers=api_headers())
        st.download_button("Save DOCX", r.content, file_name=f"risk_report_{doc_id}.docx")


def semantic_search_tab():
    st.subheader("🔎 Semantic Search")
    doc_id = st.number_input("Document ID", min_value=1, step=1)
    query = st.text_input("Ask a question (e.g. 'Show payment terms', 'What are the termination conditions?')")
    if st.button("Search") and query:
        with st.spinner("Searching..."):
            resp = requests.post(f"{API_URL}/documents/{int(doc_id)}/search", json={"query": query}, headers=api_headers())
        if resp.status_code == 200:
            result = resp.json()
            st.markdown("**Answer:**")
            st.write(result["answer"])
            if result.get("relevant_excerpts"):
                st.markdown("**Relevant excerpts:**")
                for ex in result["relevant_excerpts"]:
                    st.info(ex)
        else:
            st.error(resp.json().get("detail", "Search failed"))


def dashboard_tab():
    st.subheader("📈 Insights Dashboard")
    resp = requests.get(f"{API_URL}/dashboard/stats", headers=api_headers())
    if resp.status_code != 200:
        st.error("Could not load dashboard")
        return
    stats = resp.json()
    c1, c2, c3 = st.columns(3)
    c1.metric("Total Documents", stats["total_documents"])
    c2.metric("Average Risk Score", stats["average_risk_score"])
    c3.metric("High-Risk Documents", stats["high_risk_documents"])

    st.markdown("### Frequently Detected Risk Types")
    if stats["frequently_detected_risks"]:
        st.bar_chart({r["risk_type"]: r["count"] for r in stats["frequently_detected_risks"]})
    else:
        st.info("No risk data yet — analyze a document first.")

    st.markdown("### Recent Activity")
    for act in stats["recent_activity"]:
        st.write(f"- `{act['timestamp']}` — **{act['action']}**: {act['detail']}")


def admin_tab():
    st.subheader("🛠️ Admin Panel")
    if st.session_state.user.get("role") != "admin":
        st.warning("You do not have admin access.")
        return

    users = requests.get(f"{API_URL}/admin/users", headers=api_headers()).json()
    docs = requests.get(f"{API_URL}/admin/documents", headers=api_headers()).json()
    stats = requests.get(f"{API_URL}/admin/stats", headers=api_headers()).json()
    logs = requests.get(f"{API_URL}/admin/logs", headers=api_headers()).json()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Users", stats["total_users"])
    c2.metric("Documents", stats["total_documents"])
    c3.metric("Analyses", stats["total_analyses"])
    c4.metric("Avg Risk Score", stats["average_risk_score"])

    st.markdown("### Users")
    st.dataframe(users, use_container_width=True)

    st.markdown("### All Documents")
    st.dataframe(docs, use_container_width=True)

    st.markdown("### System Logs")
    st.dataframe(logs, use_container_width=True)


# ---------------- Main ----------------
def main():
    if not st.session_state.token:
        login_register_screen()
        return

    with st.sidebar:
        st.write(f"👤 Logged in as **{st.session_state.user['username']}** ({st.session_state.user['role']})")
        if st.button("Logout"):
            st.session_state.token = None
            st.session_state.user = None
            st.rerun()

    tabs = st.tabs(["Upload & Analyze", "Analysis View", "Semantic Search", "Dashboard", "Admin"])
    with tabs[0]:
        upload_and_analyze_tab()
    with tabs[1]:
        doc_id = st.session_state.get("view_doc_id") or st.session_state.get("last_doc_id")
        if doc_id:
            render_analysis(doc_id)
        else:
            st.info("Upload and analyze a document first, or click 'View Analysis' from the Upload tab.")
    with tabs[2]:
        semantic_search_tab()
    with tabs[3]:
        dashboard_tab()
    with tabs[4]:
        admin_tab()


if __name__ == "__main__":
    main()
