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
