"""
main.py
FastAPI app wiring together upload, versioning, verification, correction
workflow, the tamper-evident audit chain, comparison, search, dashboard,
and demo-data endpoints.

Run with:  uvicorn main:app --reload --port 8000
"""
import os
import re
import shutil
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import or_

from database import Base, engine, get_db, UPLOAD_DIR
import models
from hashing import compute_file_hash, extract_pdf_text
from audit import append_audit_event, verify_audit_chain
from integrity import verify_integrity, compute_integrity_report
from comparison import compare_texts
from demo_data import load_demo_data, simulate_tampering
import schemas
from investigation import (
    run_investigation,
    search_case_records,
    search_case_audit_events,
    generate_case_timeline,
    verify_case_integrity_and_ledger,
    verify_case_authorization,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Medico-Legal Records Retrieval & Integrity System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _safe_filename(name: str) -> str:
    """Strip path components and disallowed characters from a filename."""
    name = os.path.basename(name or "upload.pdf")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return name or "upload.pdf"


def _get_record_or_404(db: Session, record_id: int) -> models.Record:
    record = db.query(models.Record).filter(models.Record.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found.")
    return record


def _current_version(db: Session, record: models.Record) -> models.RecordVersion:
    version = (
        db.query(models.RecordVersion)
        .filter(
            models.RecordVersion.record_id == record.id,
            models.RecordVersion.version_number == record.current_version,
        )
        .first()
    )
    if not version:
        raise HTTPException(status_code=404, detail="Current version not found.")
    return version


@app.get("/")
def root():
    return {
        "service": "Medico-Legal Records Retrieval & Integrity System",
        "status": "running",
        "disclaimer": (
            "This prototype is a records management and integrity-verification "
            "tool. It does not provide medical, legal, or forensic advice and "
            "does not determine the factual authenticity or legal admissibility "
            "of records. Use synthetic data only."
        ),
    }


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

@app.get("/records")
def list_records(db: Session = Depends(get_db)):
    records = db.query(models.Record).order_by(models.Record.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "case_id": r.case_id,
            "patient_id": r.patient_id,
            "record_type": r.record_type,
            "record_date": r.record_date,
            "current_version": r.current_version,
            "status": r.status,
            "created_at": r.created_at,
        }
        for r in records
    ]


@app.post("/records/upload")
async def upload_record(
    case_id: str = Form(...),
    patient_id: str = Form(...),
    record_type: str = Form(...),
    record_date: str = Form(...),
    created_by: str = Form("Dr. A"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if file.content_type not in ("application/pdf", "application/octet-stream") and \
            not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    existing = db.query(models.Record).filter(
        models.Record.case_id == case_id,
        models.Record.record_type == record_type
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"A record with case_id '{case_id}' and type '{record_type}' already exists.")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds the 10 MB upload limit.")
    if len(file_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    safe_name = _safe_filename(f"{case_id}_v1_{_safe_filename(file.filename)}")
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(file_path, "wb") as f:
        f.write(file_bytes)

    file_hash = compute_file_hash(file_bytes)
    extracted_text = extract_pdf_text(file_path)

    record = models.Record(
        case_id=case_id,
        patient_id=patient_id,
        record_type=record_type,
        record_date=record_date,
        file_name=safe_name,
        current_version=1,
        status="VERIFIED",
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    version = models.RecordVersion(
        record_id=record.id,
        version_number=1,
        file_path=file_path,
        sha256_hash=file_hash,
        extracted_text=extracted_text,
        change_reason="Original upload",
        created_by=created_by,
        status="ORIGINAL",
    )
    db.add(version)
    db.commit()

    append_audit_event(db, record.id, "RECORD_CREATED", created_by,
                        details=f"Record {case_id} uploaded")
    append_audit_event(db, record.id, "HASH_REGISTERED", "System",
                        details="SHA-256 fingerprint registered for version 1",
                        document_hash=file_hash)
    append_audit_event(db, record.id, "RECORD_VERIFIED", "System",
                        details="Initial integrity check passed",
                        document_hash=file_hash)

    return {"success": True, "record_id": record.id, "case_id": record.case_id, "sha256_hash": file_hash}


@app.get("/records/{record_id}")
def get_record(record_id: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    version = _current_version(db, record)
    return {
        "id": record.id,
        "case_id": record.case_id,
        "patient_id": record.patient_id,
        "record_type": record.record_type,
        "record_date": record.record_date,
        "current_version": record.current_version,
        "status": record.status,
        "created_at": record.created_at,
        "registered_hash": version.sha256_hash,
    }


@app.post("/records/{record_id}/verify")
def verify_record(record_id: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    report = compute_integrity_report(db, record)

    new_status = "VERIFIED" if report["verification"].get("verified") and report["risk_score"] < 26 else "INTEGRITY_ALERT"
    record.status = new_status
    db.commit()

    append_audit_event(
        db, record.id,
        "RECORD_VERIFIED" if new_status == "VERIFIED" else "INTEGRITY_CHECK_FAILED",
        "System",
        details=f"Verify Integrity clicked. Risk score {report['risk_score']} ({report['risk_band']}).",
        document_hash=report["verification"].get("current_hash"),
    )

    return report


@app.get("/records/{record_id}/versions")
def get_versions(record_id: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    versions = (
        db.query(models.RecordVersion)
        .filter(models.RecordVersion.record_id == record_id)
        .order_by(models.RecordVersion.version_number)
        .all()
    )
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "sha256_hash": v.sha256_hash,
            "change_reason": v.change_reason,
            "created_by": v.created_by,
            "created_at": v.created_at,
            "status": v.status,
            "is_current": v.version_number == record.current_version,
        }
        for v in versions
    ]


@app.get("/records/{record_id}/compare/{v1}/{v2}")
def compare_versions(record_id: int, v1: int, v2: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    version1 = (
        db.query(models.RecordVersion)
        .filter(models.RecordVersion.record_id == record_id, models.RecordVersion.version_number == v1)
        .first()
    )
    version2 = (
        db.query(models.RecordVersion)
        .filter(models.RecordVersion.record_id == record_id, models.RecordVersion.version_number == v2)
        .first()
    )
    if not version1 or not version2:
        raise HTTPException(status_code=404, detail="One or both versions not found.")

    diff = compare_texts(version1.extracted_text or "", version2.extracted_text or "")
    return {
        "record_id": record_id,
        "version_1": v1,
        "version_2": v2,
        "hash_1": version1.sha256_hash,
        "hash_2": version2.sha256_hash,
        **diff,
    }


# ---------------------------------------------------------------------------
# Corrections
# ---------------------------------------------------------------------------

@app.post("/records/{record_id}/correction")
async def request_correction(
    record_id: int,
    reason: str = Form(...),
    submitted_by: str = Form("Dr. A"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    record = _get_record_or_404(db, record_id)
    current_version = _current_version(db, record)

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds the 10 MB upload limit.")

    next_version_num = record.current_version + 1
    safe_name = _safe_filename(f"{record.case_id}_v{next_version_num}_proposed_{_safe_filename(file.filename)}")
    proposed_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(proposed_path, "wb") as f:
        f.write(file_bytes)

    correction = models.CorrectionRequest(
        record_id=record.id,
        previous_version_id=current_version.id,
        proposed_file_path=proposed_path,
        reason=reason,
        submitted_by=submitted_by,
        status="PENDING",
    )
    db.add(correction)
    record.status = "PENDING_CORRECTION"
    db.commit()
    db.refresh(correction)

    append_audit_event(db, record.id, "CORRECTION_REQUESTED", submitted_by,
                        details=f"Reason: {reason}")

    return {"success": True, "correction_id": correction.id, "status": correction.status}


@app.get("/corrections")
def list_corrections(db: Session = Depends(get_db)):
    corrections = db.query(models.CorrectionRequest).order_by(models.CorrectionRequest.submitted_at.desc()).all()
    result = []
    for c in corrections:
        record = db.query(models.Record).filter(models.Record.id == c.record_id).first()
        result.append({
            "id": c.id,
            "record_id": c.record_id,
            "case_id": record.case_id if record else None,
            "reason": c.reason,
            "submitted_by": c.submitted_by,
            "submitted_at": c.submitted_at,
            "status": c.status,
            "reviewed_by": c.reviewed_by,
            "reviewed_at": c.reviewed_at,
            "review_comment": c.review_comment,
        })
    return result


@app.post("/corrections/{correction_id}/approve")
def approve_correction(correction_id: int, reviewed_by: str = Form("Reviewer B"),
                        review_comment: str = Form(""), db: Session = Depends(get_db)):
    correction = db.query(models.CorrectionRequest).filter(models.CorrectionRequest.id == correction_id).first()
    if not correction:
        raise HTTPException(status_code=404, detail="Correction request not found.")
    if correction.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Correction is already {correction.status}.")

    record = _get_record_or_404(db, correction.record_id)

    with open(correction.proposed_file_path, "rb") as f:
        file_bytes = f.read()
    new_hash = compute_file_hash(file_bytes)
    new_extracted_text = extract_pdf_text(correction.proposed_file_path)

    # Mark old current version as superseded.
    old_current = _current_version(db, record)
    old_current.status = "SUPERSEDED"

    next_version_num = record.current_version + 1
    new_version = models.RecordVersion(
        record_id=record.id,
        version_number=next_version_num,
        file_path=correction.proposed_file_path,
        sha256_hash=new_hash,
        extracted_text=new_extracted_text,
        change_reason=correction.reason,
        created_by=reviewed_by,
        status="CURRENT",
    )
    db.add(new_version)

    correction.status = "APPROVED"
    correction.reviewed_by = reviewed_by
    correction.review_comment = review_comment
    from datetime import datetime, timezone
    correction.reviewed_at = datetime.now(timezone.utc)

    record.current_version = next_version_num
    record.status = "VERIFIED"
    db.commit()

    append_audit_event(db, record.id, "CORRECTION_APPROVED", reviewed_by,
                        details=f"Correction #{correction.id} approved. Reason: {correction.reason}")
    append_audit_event(db, record.id, "VERSION_CREATED", reviewed_by,
                        details=f"Version {next_version_num} created from approved correction",
                        document_hash=new_hash)
    append_audit_event(db, record.id, "RECORD_VERIFIED", "System",
                        details="Authorized version change verified",
                        document_hash=new_hash)

    return {"success": True, "new_version": next_version_num, "sha256_hash": new_hash}


@app.post("/corrections/{correction_id}/reject")
def reject_correction(correction_id: int, reviewed_by: str = Form("Reviewer B"),
                       review_comment: str = Form(""), db: Session = Depends(get_db)):
    correction = db.query(models.CorrectionRequest).filter(models.CorrectionRequest.id == correction_id).first()
    if not correction:
        raise HTTPException(status_code=404, detail="Correction request not found.")
    if correction.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Correction is already {correction.status}.")

    record = _get_record_or_404(db, correction.record_id)

    correction.status = "REJECTED"
    correction.reviewed_by = reviewed_by
    correction.review_comment = review_comment
    from datetime import datetime, timezone
    correction.reviewed_at = datetime.now(timezone.utc)

    record.status = "VERIFIED"
    db.commit()

    append_audit_event(db, record.id, "CORRECTION_REJECTED", reviewed_by,
                        details=f"Correction #{correction.id} rejected. Comment: {review_comment}")

    return {"success": True, "status": "REJECTED"}


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------

@app.get("/records/{record_id}/audit")
def get_audit_trail(record_id: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    events = (
        db.query(models.AuditEvent)
        .filter(models.AuditEvent.record_id == record_id)
        .order_by(models.AuditEvent.id)
        .all()
    )
    return [
        {
            "id": e.id,
            "event_type": e.event_type,
            "user": e.user,
            "timestamp": e.timestamp,
            "details": e.details,
            "document_hash": e.document_hash,
            "previous_event_hash": e.previous_event_hash,
            "event_hash": e.event_hash,
        }
        for e in events
    ]


@app.post("/records/{record_id}/verify-audit-chain")
def verify_chain(record_id: int, db: Session = Depends(get_db)):
    _get_record_or_404(db, record_id)
    return verify_audit_chain(db, record_id)


# ---------------------------------------------------------------------------
# Search & dashboard
# ---------------------------------------------------------------------------

@app.get("/search")
def search_records(q: str = "", db: Session = Depends(get_db)):
    if not q.strip():
        return []
    like = f"%{q.strip()}%"
    records = (
        db.query(models.Record)
        .filter(or_(
            models.Record.case_id.ilike(like),
            models.Record.patient_id.ilike(like),
            models.Record.record_type.ilike(like),
        ))
        .order_by(models.Record.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "case_id": r.case_id,
            "patient_id": r.patient_id,
            "record_type": r.record_type,
            "current_version": r.current_version,
            "status": r.status,
        }
        for r in records
    ]


@app.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    total = db.query(models.Record).count()
    verified = db.query(models.Record).filter(models.Record.status == "VERIFIED").count()
    pending = db.query(models.CorrectionRequest).filter(models.CorrectionRequest.status == "PENDING").count()
    alerts = db.query(models.Record).filter(models.Record.status == "INTEGRITY_ALERT").count()
    recent = (
        db.query(models.Record)
        .order_by(models.Record.created_at.desc())
        .limit(5)
        .all()
    )
    return {
        "total_records": total,
        "verified": verified,
        "pending_corrections": pending,
        "integrity_alerts": alerts,
        "recent_records": [
            {
                "id": r.id,
                "case_id": r.case_id,
                "patient_id": r.patient_id,
                "record_type": r.record_type,
                "current_version": r.current_version,
                "status": r.status,
            }
            for r in recent
        ],
    }


# ---------------------------------------------------------------------------
# Demo data & tampering simulation
# ---------------------------------------------------------------------------

@app.post("/demo/load")
def demo_load(db: Session = Depends(get_db)):
    created = load_demo_data(db)
    return {"success": True, "created_case_ids": created}


@app.post("/records/{record_id}/simulate-tampering")
def demo_simulate_tampering(record_id: int, db: Session = Depends(get_db)):
    record = _get_record_or_404(db, record_id)
    result = simulate_tampering(db, record)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Unable to simulate tampering."))
    return result


# ---------------------------------------------------------------------------
# AI Investigation Assistant & Case APIs
# ---------------------------------------------------------------------------

@app.post("/api/investigate")
def api_investigate(req: schemas.InvestigationQueryRequest, db: Session = Depends(get_db)):
    return run_investigation(db, req.model_dump())


@app.get("/api/cases/{case_id}/records")
def get_case_records(
    case_id: str,
    user_id: str = "USER-001",
    role: str = "INVESTIGATOR",
    organization: str = "MedLegal-Corp",
    db: Session = Depends(get_db)
):
    if not verify_case_authorization(user_id, role, organization, case_id):
        raise HTTPException(status_code=403, detail="Access denied. You are not authorized to access this case.")
    return search_case_records(db, case_id)


@app.get("/api/cases/{case_id}/audit")
def get_case_audit(
    case_id: str,
    user_id: str = "USER-001",
    role: str = "INVESTIGATOR",
    organization: str = "MedLegal-Corp",
    db: Session = Depends(get_db)
):
    if not verify_case_authorization(user_id, role, organization, case_id):
        raise HTTPException(status_code=403, detail="Access denied. You are not authorized to access this case.")
    records = search_case_records(db, case_id)
    rec_ids = [r["id"] for r in records]
    return search_case_audit_events(db, rec_ids)


@app.get("/api/cases/{case_id}/timeline")
def get_case_timeline(
    case_id: str,
    user_id: str = "USER-001",
    role: str = "INVESTIGATOR",
    organization: str = "MedLegal-Corp",
    db: Session = Depends(get_db)
):
    if not verify_case_authorization(user_id, role, organization, case_id):
        raise HTTPException(status_code=403, detail="Access denied. You are not authorized to access this case.")
    records = search_case_records(db, case_id)
    rec_ids = [r["id"] for r in records]
    audit_events = search_case_audit_events(db, rec_ids)
    integrity_data = verify_case_integrity_and_ledger(db, records)
    return generate_case_timeline(records, audit_events, integrity_data)


@app.get("/api/cases/{case_id}/integrity")
def get_case_integrity(
    case_id: str,
    user_id: str = "USER-001",
    role: str = "INVESTIGATOR",
    organization: str = "MedLegal-Corp",
    db: Session = Depends(get_db)
):
    if not verify_case_authorization(user_id, role, organization, case_id):
        raise HTTPException(status_code=403, detail="Access denied. You are not authorized to access this case.")
    records = search_case_records(db, case_id)
    return verify_case_integrity_and_ledger(db, records)
