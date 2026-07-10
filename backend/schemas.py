from pydantic import BaseModel, field_validator
from typing import Optional, List
import re
import datetime

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------- Auth ----------
class UserCreate(BaseModel):
    username: str
    email: str
    full_name: Optional[str] = None
    password: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, v):
        if not EMAIL_REGEX.match(v):
            raise ValueError("Invalid email address format")
        return v

    @field_validator("username")
    @classmethod
    def validate_username(cls, v):
        if len(v) < 3:
            raise ValueError("Username must be at least 3 characters")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError("Password must be at least 6 characters")
        return v


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str]
    role: str
    created_at: datetime.datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Documents ----------
class DocumentOut(BaseModel):
    id: int
    original_filename: str
    file_type: str
    upload_date: datetime.datetime
    status: str

    class Config:
        from_attributes = True


class RiskItemOut(BaseModel):
    risk_type: str
    title: str
    description: str
    confidence_score: float
    explanation: str
    severity: str

    class Config:
        from_attributes = True


class AnalysisOut(BaseModel):
    id: int
    document_id: int
    contract_type: Optional[str]
    parties: Optional[str]
    effective_date: Optional[str]
    expiry_date: Optional[str]
    payment_terms: Optional[str]
    renewal_clause: Optional[str]
    confidentiality_clause: Optional[str]
    termination_clause: Optional[str]
    responsibilities: Optional[str]
    executive_summary: Optional[str]
    key_obligations: Optional[str]
    important_dates: Optional[str]
    recommended_actions: Optional[str]
    risk_score: float
    risks: List[RiskItemOut] = []

    class Config:
        from_attributes = True


class SearchQuery(BaseModel):
    query: str


class SearchResult(BaseModel):
    answer: str
    relevant_excerpts: List[str] = []


class DashboardStats(BaseModel):
    total_documents: int
    average_risk_score: float
    high_risk_documents: int
    frequently_detected_risks: List[dict]
    recent_activity: List[dict]
