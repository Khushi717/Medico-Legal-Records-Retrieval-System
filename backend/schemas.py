"""
schemas.py
Pydantic models used for API responses. Kept intentionally loose (dict-friendly)
since this is a hackathon prototype - FastAPI will still validate/serialize types.
"""
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class RecordOut(BaseModel):
    id: int
    case_id: str
    patient_id: str
    record_type: str
    record_date: str
    file_name: str
    current_version: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class VersionOut(BaseModel):
    id: int
    record_id: int
    version_number: int
    sha256_hash: str
    change_reason: str
    created_by: str
    created_at: datetime
    status: str

    class Config:
        from_attributes = True


class CorrectionOut(BaseModel):
    id: int
    record_id: int
    previous_version_id: int
    reason: str
    submitted_by: str
    submitted_at: datetime
    status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    review_comment: Optional[str] = None

    class Config:
        from_attributes = True


class AuditEventOut(BaseModel):
    id: int
    record_id: int
    event_type: str
    user: str
    timestamp: datetime
    details: str
    document_hash: Optional[str] = None
    previous_event_hash: str
    event_hash: str

    class Config:
        from_attributes = True


class CorrectionApproveRequest(BaseModel):
    reviewed_by: str = "Reviewer B"
    review_comment: Optional[str] = ""


class CorrectionRejectRequest(BaseModel):
    reviewed_by: str = "Reviewer B"
    review_comment: Optional[str] = ""


class InvestigationQueryRequest(BaseModel):
    query: str
    user_id: Optional[str] = "USER-001"
    role: Optional[str] = "INVESTIGATOR"
    organization: Optional[str] = "MedLegal-Corp"
    case_id: Optional[str] = None


class StructuredQuery(BaseModel):
    case_id: Optional[str] = None
    request_records: bool = True
    request_audit: bool = True
    request_integrity: bool = True
    request_timeline: bool = True
    specific_record_id: Optional[str] = None
    intent: str = "GENERAL_INVESTIGATION"


class AuditIssue(BaseModel):
    record_id: Optional[str] = None
    event: str
    timestamp: Optional[str] = None
    severity: str = "HIGH"
    details: str
    requires_review: bool = True


class TimelineEvent(BaseModel):
    timestamp: str
    event_type: str
    record_id: Optional[str] = None
    actor: str = "System"
    description: str
    details: Optional[str] = ""


class InvestigationResult(BaseModel):
    case_id: str
    authorized: bool = True
    explanation: str
    facts: List[str] = []
    interpretations: List[str] = []
    record_count: int = 0
    verified_count: int = 0
    mismatch_count: int = 0
    records: List[dict] = []
    audit_event_count: int = 0
    audit_events: List[dict] = []
    audit_issues: List[dict] = []
    timeline: List[dict] = []
    suggested_actions: List[dict] = []
