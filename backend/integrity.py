"""
integrity.py
- verify_integrity(): recomputes the SHA-256 of the file currently on disk
  for a record's current version and compares it to the registered hash.
- compute_risk_score(): a simple, fully-explainable rule-based score.
  This is intentionally NOT machine learning / AI — every point is
  traceable to a specific, named reason.
"""
from sqlalchemy.orm import Session

from models import Record, RecordVersion, CorrectionRequest
from hashing import compute_file_hash_from_path
from comparison import compare_texts, SENSITIVE_FIELDS

RISK_WEIGHTS = {
    "hash_mismatch": 30,
    "sensitive_field_changed": 20,
    "no_correction_request": 25,
    "no_approval": 25,
}


def risk_band(score: int) -> str:
    if score <= 25:
        return "LOW"
    if score <= 50:
        return "MEDIUM"
    if score <= 75:
        return "HIGH"
    return "CRITICAL"


def verify_integrity(db: Session, record: Record) -> dict:
    """
    Recompute the hash of the current version's file on disk and compare
    against the stored (registered) hash for that version.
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
        return {"verified": False, "error": "Current version not found."}

    try:
        current_hash = compute_file_hash_from_path(current_version.file_path)
    except FileNotFoundError:
        return {
            "verified": False,
            "error": "Stored file is missing from disk.",
            "registered_hash": current_version.sha256_hash,
        }

    matches = current_hash == current_version.sha256_hash

    return {
        "verified": matches,
        "registered_hash": current_version.sha256_hash,
        "current_hash": current_hash,
        "version_number": current_version.version_number,
    }


def compute_integrity_report(db: Session, record: Record) -> dict:
    """
    Full explainable report combining:
      - hash verification result
      - sensitive-field change detection (vs. the immediately preceding version)
      - whether a correction request exists / was approved
      - a rule-based, human-readable risk score
    """
    verification = verify_integrity(db, record)

    current_version = (
        db.query(RecordVersion)
        .filter(
            RecordVersion.record_id == record.id,
            RecordVersion.version_number == record.current_version,
        )
        .first()
    )
    previous_version = (
        db.query(RecordVersion)
        .filter(
            RecordVersion.record_id == record.id,
            RecordVersion.version_number == record.current_version - 1,
        )
        .first()
    )

    sensitive_changes = []
    diff = None
    if previous_version and current_version:
        diff = compare_texts(previous_version.extracted_text, current_version.extracted_text)
        sensitive_changes = diff["sensitive_changes"]

    # Look for a correction request tied to this version transition.
    relevant_correction = None
    if previous_version:
        relevant_correction = (
            db.query(CorrectionRequest)
            .filter(
                CorrectionRequest.record_id == record.id,
                CorrectionRequest.previous_version_id == previous_version.id,
            )
            .order_by(CorrectionRequest.id.desc())
            .first()
        )

    reasons = []
    score = 0
    hash_ok = verification.get("verified", True)

    if not hash_ok:
        score += RISK_WEIGHTS["hash_mismatch"]
        reasons.append("Document hash changed since it was registered")

    if sensitive_changes:
        score += RISK_WEIGHTS["sensitive_field_changed"]
        reasons.append(f"Sensitive field(s) changed: {', '.join(sensitive_changes)}")

    # Only apply the "no correction / no approval" penalties when something
    # actually looks off (hash mismatch OR sensitive change on this version).
    looks_suspicious = (not hash_ok) or bool(sensitive_changes)
    if looks_suspicious:
        if relevant_correction is None:
            score += RISK_WEIGHTS["no_correction_request"]
            reasons.append("No correction request exists for this change")
        elif relevant_correction.status != "APPROVED":
            score += RISK_WEIGHTS["no_approval"]
            reasons.append(f"Correction request exists but status is '{relevant_correction.status}', not approved")

    score = min(score, 100)
    band = risk_band(score)

    if not reasons:
        reasons.append("No integrity inconsistencies detected")

    return {
        "verification": verification,
        "sensitive_changes": sensitive_changes,
        "diff": diff,
        "correction_status": relevant_correction.status if relevant_correction else None,
        "risk_score": score,
        "risk_band": band,
        "reasons": reasons,
        # This system intentionally never claims factual fraud - only that
        # an inconsistency exists relative to recorded history.
        "note": "Possible unauthorized modification detected." if looks_suspicious and score >= 26
                else "No integrity inconsistencies detected.",
    }
