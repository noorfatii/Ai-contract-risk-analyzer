import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Float, DateTime, ForeignKey, Enum
)
from sqlalchemy.orm import relationship
import enum
from backend.database import Base


class RoleEnum(str, enum.Enum):
    user = "user"
    admin = "admin"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(128), unique=True, index=True, nullable=False)
    full_name = Column(String(128), nullable=True)
    hashed_password = Column(String(256), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.user, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    is_active = Column(Integer, default=1)

    documents = relationship("Document", back_populates="owner")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    original_filename = Column(String(256), nullable=False)
    stored_path = Column(String(512), nullable=False)
    file_type = Column(String(16), nullable=False)
    upload_date = Column(DateTime, default=datetime.datetime.utcnow)
    status = Column(String(32), default="uploaded")  # uploaded, analyzing, analyzed, failed
    extracted_text = Column(Text, nullable=True)

    owner = relationship("User", back_populates="documents")
    analysis = relationship("Analysis", back_populates="document", uselist=False)


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)

    contract_type = Column(String(128), nullable=True)
    parties = Column(Text, nullable=True)          # JSON string list
    effective_date = Column(String(64), nullable=True)
    expiry_date = Column(String(64), nullable=True)
    payment_terms = Column(Text, nullable=True)
    renewal_clause = Column(Text, nullable=True)
    confidentiality_clause = Column(Text, nullable=True)
    termination_clause = Column(Text, nullable=True)
    responsibilities = Column(Text, nullable=True)

    executive_summary = Column(Text, nullable=True)
    key_obligations = Column(Text, nullable=True)   # JSON string list
    important_dates = Column(Text, nullable=True)   # JSON string list
    recommended_actions = Column(Text, nullable=True)  # JSON string list

    risk_score = Column(Float, default=0.0)         # 0-100
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    document = relationship("Document", back_populates="analysis")
    risks = relationship("RiskItem", back_populates="analysis", cascade="all, delete-orphan")


class RiskItem(Base):
    __tablename__ = "risk_items"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("analyses.id"), nullable=False)
    risk_type = Column(String(64), nullable=False)   # missing_clause, high_risk, ambiguous, payment, red_flag
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=False)
    confidence_score = Column(Float, nullable=False)  # 0-1
    explanation = Column(Text, nullable=False)
    severity = Column(String(16), default="medium")   # low, medium, high

    analysis = relationship("Analysis", back_populates="risks")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(256), nullable=False)
    detail = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
