import json
import datetime
from collections import Counter
from typing import List

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from backend.database import Base, engine, get_db
from backend import models, schemas, auth, document_processor, ai_service, report_generator

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI-Powered Contract & Legal Document Risk Analyzer",
    description="Teyzix Core Internship — Task AI-3",
    version="1.0.0",
)

import os

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def log_activity(db: Session, user_id: int, action: str, detail: str = ""):
    entry = models.ActivityLog(user_id=user_id, action=action, detail=detail)
    db.add(entry)
    db.commit()


# ============================================================
# AUTH
# ============================================================
@app.post("/auth/register", response_model=schemas.UserOut, tags=["Auth"])
def register(payload: schemas.UserCreate, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.username == payload.username).first():
        raise HTTPException(400, "Username already taken")
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(400, "Email already registered")

    # first ever user becomes admin automatically
    is_first_user = db.query(models.User).count() == 0
    user = models.User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=auth.hash_password(payload.password),
        role=models.RoleEnum.admin if is_first_user else models.RoleEnum.user,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_activity(db, user.id, "register", f"New user registered: {user.username}")
    return user


@app.post("/auth/login", response_model=schemas.Token, tags=["Auth"])
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password")
    token = auth.create_access_token({"sub": user.username, "role": user.role.value})
    log_activity(db, user.id, "login", "User logged in")
    return {"access_token": token, "token_type": "bearer"}


@app.get("/auth/me", response_model=schemas.UserOut, tags=["Auth"])
def me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user


@app.put("/auth/me", response_model=schemas.UserOut, tags=["Auth"])
def update_profile(
    full_name: str = None,
    email: str = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    if full_name is not None:
        current_user.full_name = full_name
    if email is not None:
        current_user.email = email
    db.commit()
    db.refresh(current_user)
    return current_user


# ============================================================
# DOCUMENTS
# ============================================================
@app.post("/documents/upload", response_model=schemas.DocumentOut, tags=["Documents"])
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    ext = document_processor.validate_file(file)
    stored_path = document_processor.save_upload(file, ext, current_user.id)
    text = document_processor.extract_text(stored_path, ext)
    document_processor.validate_extracted_text(text)

    document = models.Document(
        owner_id=current_user.id,
        original_filename=file.filename,
        stored_path=stored_path,
        file_type=ext.lstrip("."),
        extracted_text=text,
        status="uploaded",
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    log_activity(db, current_user.id, "upload_document", f"Uploaded {file.filename}")
    return document


@app.post("/documents/{document_id}/analyze", response_model=schemas.AnalysisOut, tags=["Documents"])
def analyze_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    document = _get_owned_document(db, document_id, current_user)

    document.status = "analyzing"
    db.commit()

    try:
        result = ai_service.analyze_document(document.extracted_text)
    except Exception as e:
        document.status = "failed"
        db.commit()
        raise HTTPException(500, f"AI analysis failed: {e}")

    # remove old analysis if re-analyzing
    if document.analysis:
        db.delete(document.analysis)
        db.commit()

    analysis = models.Analysis(
        document_id=document.id,
        contract_type=result.get("contract_type"),
        parties=json.dumps(result.get("parties", [])),
        effective_date=result.get("effective_date"),
        expiry_date=result.get("expiry_date"),
        payment_terms=result.get("payment_terms"),
        renewal_clause=result.get("renewal_clause"),
        confidentiality_clause=result.get("confidentiality_clause"),
        termination_clause=result.get("termination_clause"),
        responsibilities=result.get("responsibilities"),
        executive_summary=result.get("executive_summary"),
        key_obligations=json.dumps(result.get("key_obligations", [])),
        important_dates=json.dumps(result.get("important_dates", [])),
        recommended_actions=json.dumps(result.get("recommended_actions", [])),
        risk_score=float(result.get("risk_score", 0) or 0),
    )
    db.add(analysis)
    db.flush()

    for r in result.get("risks", []):
        db.add(models.RiskItem(
            analysis_id=analysis.id,
            risk_type=r.get("risk_type", "high_risk"),
            title=r.get("title", "Untitled risk"),
            description=r.get("description", ""),
            confidence_score=float(r.get("confidence_score", 0.5)),
            explanation=r.get("explanation", ""),
            severity=r.get("severity", "medium"),
        ))

    document.status = "analyzed"
    db.commit()
    db.refresh(analysis)

    log_activity(db, current_user.id, "analyze_document", f"Analyzed document #{document.id}")
    return analysis


@app.get("/documents/{document_id}/analysis", response_model=schemas.AnalysisOut, tags=["Documents"])
def get_analysis(document_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    document = _get_owned_document(db, document_id, current_user)
    if not document.analysis:
        raise HTTPException(404, "Document has not been analyzed yet")
    return document.analysis


@app.post("/documents/{document_id}/search", response_model=schemas.SearchResult, tags=["Documents"])
def search_document(
    document_id: int,
    payload: schemas.SearchQuery,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    document = _get_owned_document(db, document_id, current_user)
    try:
        result = ai_service.semantic_search(document.extracted_text, payload.query)
    except Exception as e:
        raise HTTPException(500, f"Semantic search failed: {e}")
    log_activity(db, current_user.id, "semantic_search", f"Doc #{document.id}: {payload.query}")
    return result


@app.get("/documents", response_model=List[schemas.DocumentOut], tags=["Documents"])
def list_documents(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    return db.query(models.Document).filter(models.Document.owner_id == current_user.id).order_by(models.Document.upload_date.desc()).all()


@app.get("/documents/{document_id}/report", tags=["Documents"])
def download_report(
    document_id: int,
    format: str = "pdf",
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    document = _get_owned_document(db, document_id, current_user)
    if not document.analysis:
        raise HTTPException(404, "Document has not been analyzed yet")

    if format == "pdf":
        path = report_generator.generate_pdf_report(document, document.analysis)
        media_type = "application/pdf"
    elif format == "docx":
        path = report_generator.generate_docx_report(document, document.analysis)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        raise HTTPException(400, "format must be 'pdf' or 'docx'")

    log_activity(db, current_user.id, "download_report", f"Doc #{document.id} as {format}")
    return FileResponse(path, media_type=media_type, filename=f"{document.original_filename}_risk_report.{format}")


def _get_owned_document(db: Session, document_id: int, current_user: models.User) -> models.Document:
    document = db.query(models.Document).filter(models.Document.id == document_id).first()
    if not document:
        raise HTTPException(404, "Document not found")
    if document.owner_id != current_user.id and current_user.role != models.RoleEnum.admin:
        raise HTTPException(403, "You do not have access to this document")
    return document


# ============================================================
# DASHBOARD
# ============================================================
@app.get("/dashboard/stats", response_model=schemas.DashboardStats, tags=["Dashboard"])
def dashboard_stats(db: Session = Depends(get_db), current_user: models.User = Depends(auth.get_current_user)):
    docs = db.query(models.Document).filter(models.Document.owner_id == current_user.id).all()
    analyses = [d.analysis for d in docs if d.analysis]

    total_documents = len(docs)
    average_risk_score = round(sum(a.risk_score for a in analyses) / len(analyses), 1) if analyses else 0.0
    high_risk_documents = sum(1 for a in analyses if a.risk_score >= 60)

    risk_counter = Counter()
    for a in analyses:
        for r in a.risks:
            risk_counter[r.risk_type] += 1
    frequently_detected_risks = [{"risk_type": k, "count": v} for k, v in risk_counter.most_common(10)]

    recent = (
        db.query(models.ActivityLog)
        .filter(models.ActivityLog.user_id == current_user.id)
        .order_by(models.ActivityLog.timestamp.desc())
        .limit(10)
        .all()
    )
    recent_activity = [{"action": r.action, "detail": r.detail, "timestamp": r.timestamp.isoformat()} for r in recent]

    return schemas.DashboardStats(
        total_documents=total_documents,
        average_risk_score=average_risk_score,
        high_risk_documents=high_risk_documents,
        frequently_detected_risks=frequently_detected_risks,
        recent_activity=recent_activity,
    )


# ============================================================
# ADMIN
# ============================================================
@app.get("/admin/users", response_model=List[schemas.UserOut], tags=["Admin"])
def admin_list_users(db: Session = Depends(get_db), admin: models.User = Depends(auth.require_admin)):
    return db.query(models.User).all()


@app.get("/admin/documents", response_model=List[schemas.DocumentOut], tags=["Admin"])
def admin_list_documents(db: Session = Depends(get_db), admin: models.User = Depends(auth.require_admin)):
    return db.query(models.Document).order_by(models.Document.upload_date.desc()).all()


@app.get("/admin/stats", tags=["Admin"])
def admin_stats(db: Session = Depends(get_db), admin: models.User = Depends(auth.require_admin)):
    total_users = db.query(models.User).count()
    total_documents = db.query(models.Document).count()
    total_analyses = db.query(models.Analysis).count()
    avg_risk = db.query(models.Analysis).all()
    avg_risk_score = round(sum(a.risk_score for a in avg_risk) / len(avg_risk), 1) if avg_risk else 0.0
    return {
        "total_users": total_users,
        "total_documents": total_documents,
        "total_analyses": total_analyses,
        "average_risk_score": avg_risk_score,
    }


@app.get("/admin/logs", tags=["Admin"])
def admin_logs(limit: int = 100, db: Session = Depends(get_db), admin: models.User = Depends(auth.require_admin)):
    logs = db.query(models.ActivityLog).order_by(models.ActivityLog.timestamp.desc()).limit(limit).all()
    return [
        {"id": l.id, "user_id": l.user_id, "action": l.action, "detail": l.detail, "timestamp": l.timestamp.isoformat()}
        for l in logs
    ]


@app.delete("/admin/documents/{document_id}", tags=["Admin"])
def admin_delete_document(document_id: int, db: Session = Depends(get_db), admin: models.User = Depends(auth.require_admin)):
    document = db.query(models.Document).filter(models.Document.id == document_id).first()
    if not document:
        raise HTTPException(404, "Document not found")
    db.delete(document)
    db.commit()
    return {"detail": "Document deleted"}


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "service": "AI Contract Risk Analyzer API", "docs": "/docs"}
