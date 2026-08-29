"""
models.py
SQLAlchemy ORM models: Record, RecordVersion, CorrectionRequest, AuditEvent.
"""
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Record(Base):
    __tablename__ = "records"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String, unique=True, index=True, nullable=False)
    patient_id = Column(String, nullable=False)
    record_type = Column(String, nullable=False)
    record_date = Column(String, nullable=False)
    file_name = Column(String, nullable=False)
    current_version = Column(Integer, default=1)
    status = Column(String, default="VERIFIED")  # VERIFIED / INTEGRITY_ALERT / PENDING_CORRECTION
    created_at = Column(DateTime, default=utcnow)

    versions = relationship(
        "RecordVersion", back_populates="record", cascade="all, delete-orphan",
        order_by="RecordVersion.version_number"
    )
    correction_requests = relationship(
        "CorrectionRequest", back_populates="record", cascade="all, delete-orphan"
    )
    audit_events = relationship(
        "AuditEvent", back_populates="record", cascade="all, delete-orphan",
        order_by="AuditEvent.id"
    )


class RecordVersion(Base):
    __tablename__ = "record_versions"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("records.id"), nullable=False)
    version_number = Column(Integer, nullable=False)
    file_path = Column(String, nullable=False)
    sha256_hash = Column(String, nullable=False)
    extracted_text = Column(Text, default="")
    change_reason = Column(String, default="")
    created_by = Column(String, default="System")
    created_at = Column(DateTime, default=utcnow)
    status = Column(String, default="ORIGINAL")  # ORIGINAL / CURRENT / SUPERSEDED

    record = relationship("Record", back_populates="versions")


class CorrectionRequest(Base):
    __tablename__ = "correction_requests"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("records.id"), nullable=False)
    previous_version_id = Column(Integer, ForeignKey("record_versions.id"), nullable=False)
    proposed_file_path = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    submitted_by = Column(String, default="Dr. A")
    submitted_at = Column(DateTime, default=utcnow)
    status = Column(String, default="PENDING")  # PENDING / APPROVED / REJECTED
    reviewed_by = Column(String, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_comment = Column(String, nullable=True)

    record = relationship("Record", back_populates="correction_requests")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(Integer, ForeignKey("records.id"), nullable=False)
    event_type = Column(String, nullable=False)
    user = Column(String, default="System")
    timestamp = Column(DateTime, default=utcnow)
    details = Column(String, default="")
    document_hash = Column(String, nullable=True)
    previous_event_hash = Column(String, nullable=False)
    event_hash = Column(String, nullable=False)

    record = relationship("Record", back_populates="audit_events")
