"""
demo_data.py
Generates synthetic, fictional medico-legal PDF records for demo purposes
only, and loads them into the database through the normal upload/version
pipeline so the audit chain and hashing all work exactly as they would for
a real upload. Also provides the "Simulate Tampering" helper.

No real patient data is used anywhere in this file.
"""
import os
import shutil
from sqlalchemy.orm import Session

from database import UPLOAD_DIR
from models import Record, RecordVersion
from hashing import compute_file_hash, extract_pdf_text
from audit import append_audit_event

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False


DEMO_RECORDS = [
    {
        "case_id": "CASE-001",
        "patient_id": "PAT-001",
        "record_type": "Injury Report",
        "record_date": "2026-08-28",
        "fields": {
            "PATIENT ID": "PAT-001",
            "AGE": "32",
            "EXAMINATION DATE": "28-08-2026",
            "FINDING": "FRACTURE DETECTED",
            "DOCTOR": "DR. A",
        },
    },
    {
        "case_id": "CASE-002",
        "patient_id": "PAT-002",
        "record_type": "Medical Examination",
        "record_date": "2026-08-27",
        "fields": {
            "PATIENT ID": "PAT-002",
            "AGE": "41",
            "EXAMINATION DATE": "27-08-2026",
            "FINDING": "SOFT TISSUE INJURY",
            "DOCTOR": "DR. B",
        },
    },
    {
        "case_id": "CASE-101",
        "patient_id": "PAT-101",
        "record_type": "Injury Report",
        "record_date": "2026-08-20",
        "fields": {
            "PATIENT ID": "PAT-101",
            "AGE": "29",
            "EXAMINATION DATE": "20-08-2026",
            "FINDING": "BLUNT FORCE TRAUMA TO RIGHT ARM",
            "DOCTOR": "DR. A",
        },
    },
    {
        "case_id": "CASE-101",
        "patient_id": "PAT-101",
        "record_type": "X-Ray Report",
        "record_date": "2026-08-21",
        "fields": {
            "PATIENT ID": "PAT-101",
            "AGE": "29",
            "EXAMINATION DATE": "21-08-2026",
            "FINDING": "RADIUS FRACTURE CONFIRMED",
            "RADIOLOGIST": "DR. C",
        },
    },
    {
        "case_id": "CASE-101",
        "patient_id": "PAT-101",
        "record_type": "Laboratory Report",
        "record_date": "2026-08-22",
        "fields": {
            "PATIENT ID": "PAT-101",
            "AGE": "29",
            "EXAMINATION DATE": "22-08-2026",
            "FINDING": "BLOOD PANEL NORMAL, ELEVATED WBC",
            "LAB TECH": "TECH D",
        },
    },
    {
        "case_id": "CASE-101",
        "patient_id": "PAT-101",
        "record_type": "Doctor Report",
        "record_date": "2026-08-23",
        "fields": {
            "PATIENT ID": "PAT-101",
            "AGE": "29",
            "EXAMINATION DATE": "23-08-2026",
            "FINDING": "CAST APPLIED, SURGERY NOT REQUIRED",
            "DOCTOR": "DR. A",
        },
    },
    {
        "case_id": "CASE-101",
        "patient_id": "PAT-101",
        "record_type": "Forensic Report",
        "record_date": "2026-08-24",
        "simulate_alert": True,
        "fields": {
            "PATIENT ID": "PAT-101",
            "AGE": "29",
            "EXAMINATION DATE": "24-08-2026",
            "FINDING": "FORENSIC ASSESSMENT OF INJURY TIMELINE",
            "EXAMINER": "DR. E",
        },
    },
]


def _fields_to_text(fields: dict) -> str:
    return "\n".join(f"{k}: {v}" for k, v in fields.items())


def _build_pdf(path: str, title: str, fields: dict):
    """
    Build a simple, clean, text-based synthetic PDF using PyMuPDF.
    Falls back to writing a plain-text file with a .pdf extension if
    PyMuPDF isn't available (still hashable/comparable, just not a "real"
    PDF - acceptable for a 3-hour prototype fallback path).
    """
    text = f"{title}\n\n" + _fields_to_text(fields)
    if PYMUPDF_AVAILABLE:
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), title, fontsize=14)
        y = 110
        for key, value in fields.items():
            page.insert_text((72, y), f"{key}: {value}", fontsize=11)
            y += 20
        doc.save(path)
        doc.close()
    else:
        with open(path, "w") as f:
            f.write(text)


def load_demo_data(db: Session) -> list:
    """Idempotently create demo records if they don't already exist."""
    created = []
    for entry in DEMO_RECORDS:
        existing = db.query(Record).filter(
            Record.case_id == entry["case_id"],
            Record.record_type == entry["record_type"]
        ).first()
        if existing:
            continue

        safe_type = entry["record_type"].replace(" ", "_")
        file_name = f"{entry['case_id']}_{safe_type}_v1.pdf"
        file_path = os.path.join(UPLOAD_DIR, file_name)
        _build_pdf(file_path, f"{entry['record_type']} - {entry['case_id']}", entry["fields"])

        with open(file_path, "rb") as f:
            file_bytes = f.read()
        file_hash = compute_file_hash(file_bytes)
        extracted_text = extract_pdf_text(file_path) or _fields_to_text(entry["fields"])

        record = Record(
            case_id=entry["case_id"],
            patient_id=entry["patient_id"],
            record_type=entry["record_type"],
            record_date=entry["record_date"],
            file_name=file_name,
            current_version=1,
            status="VERIFIED",
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        creator = entry["fields"].get("DOCTOR") or entry["fields"].get("EXAMINER") or entry["fields"].get("RADIOLOGIST") or "Dr. A"
        version = RecordVersion(
            record_id=record.id,
            version_number=1,
            file_path=file_path,
            sha256_hash=file_hash,
            extracted_text=extracted_text,
            change_reason="Original upload",
            created_by=creator,
            status="ORIGINAL",
        )
        db.add(version)
        db.commit()

        append_audit_event(db, record.id, "RECORD_CREATED", version.created_by,
                            details=f"Record {entry['case_id']} ({entry['record_type']}) created")
        append_audit_event(db, record.id, "HASH_REGISTERED", "System",
                            details="SHA-256 fingerprint registered for version 1",
                            document_hash=file_hash)
        append_audit_event(db, record.id, "RECORD_VERIFIED", "System",
                            details="Initial integrity check passed",
                            document_hash=file_hash)

        if entry.get("simulate_alert"):
            simulate_tampering(db, record)

        if entry["case_id"] not in created:
            created.append(entry["case_id"])

    return created


def simulate_tampering(db: Session, record: Record) -> dict:
    """
    Copies the CURRENT version's file, tampers with a synthetic field
    (AGE), and overwrites the on-disk file for the current version WITHOUT
    creating a new version or audit trail entry — this mimics an
    unauthorized/undocumented modification for demo purposes.

    NOTE: this deliberately does NOT go through the correction workflow,
    which is the whole point: the system should catch it on next verify.
    """
    current_version = (
        db.query(RecordVersion)
        .filter(
            RecordVersion.record_id == record.id,
            RecordVersion.version_number == record.current_version,
        )
        .first()
    )
    if not current_version:
        return {"success": False, "error": "Current version not found."}

    original_text = current_version.extracted_text or ""
    if "AGE:" not in original_text.upper():
        # Nothing to tamper with in a predictable way; still touch the file
        # bytes so the hash changes, which is the core demo point.
        tampered_text = original_text + "\nTAMPERED: TRUE"
    else:
        lines = original_text.splitlines()
        new_lines = []
        for line in lines:
            if line.strip().upper().startswith("AGE:"):
                parts = line.split(":", 1)
                try:
                    old_age = int(parts[1].strip())
                    new_lines.append(f"AGE: {old_age + 3}")
                except ValueError:
                    new_lines.append(line)
            else:
                new_lines.append(line)
        tampered_text = "\n".join(new_lines)

    fields = {}
    for line in tampered_text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip().upper()] = v.strip()

    # Rebuild the PDF in place with the tampered content (same file_path).
    _build_pdf(current_version.file_path, f"{record.record_type} - {record.case_id}", fields)

    with open(current_version.file_path, "rb") as f:
        new_bytes = f.read()
    new_hash = compute_file_hash(new_bytes)
    new_extracted = extract_pdf_text(current_version.file_path) or tampered_text

    # We intentionally do NOT update sha256_hash on the version row - that's
    # the "registered" hash. We DO update extracted_text so the comparison
    # view can show what changed, mirroring a real tamper scenario where the
    # content changed but the system's registered fingerprint did not.
    current_version.extracted_text = new_extracted
    db.commit()

    record.status = "INTEGRITY_ALERT"
    db.commit()

    return {
        "success": True,
        "registered_hash": current_version.sha256_hash,
        "new_file_hash": new_hash,
    }
