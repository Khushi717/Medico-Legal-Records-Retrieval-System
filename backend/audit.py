"""
audit.py
Tamper-Evident Audit Chain (NOT blockchain — no consensus, no distributed
ledger, just a locally hash-linked event log, which is the correct scope
for a records-integrity prototype).

Each AuditEvent stores:
  - previous_event_hash: the event_hash of the prior event for this record
    (or a genesis value "0" * 64 for the very first event)
  - event_hash: sha256 of this event's own fields + previous_event_hash

Because each event's hash depends on the previous event's hash, altering
any single event (or deleting/reordering events) breaks the chain from
that point forward — that's what makes it "tamper-evident".
"""
import hashlib
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from models import AuditEvent

GENESIS_HASH = "0" * 64


def _hash_event(record_id: int, event_type: str, user: str, timestamp: str,
                 details: str, document_hash: str, previous_event_hash: str) -> str:
    """Deterministically hash the event's fields together with the previous hash."""
    payload = "|".join([
        str(record_id),
        event_type,
        user,
        timestamp,
        details or "",
        document_hash or "",
        previous_event_hash,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_event(db: Session, record_id: int, event_type: str, user: str,
                        details: str = "", document_hash: str = None) -> AuditEvent:
    """
    Create and persist a new audit event, linked to the previous event for
    this record (or GENESIS_HASH if this is the first event).
    """
    last_event = (
        db.query(AuditEvent)
        .filter(AuditEvent.record_id == record_id)
        .order_by(AuditEvent.id.desc())
        .first()
    )
    previous_event_hash = last_event.event_hash if last_event else GENESIS_HASH

    timestamp = datetime.now(timezone.utc)
    timestamp_str = timestamp.isoformat()

    event_hash = _hash_event(
        record_id, event_type, user, timestamp_str, details, document_hash,
        previous_event_hash,
    )

    event = AuditEvent(
        record_id=record_id,
        event_type=event_type,
        user=user,
        timestamp=timestamp,
        details=details,
        document_hash=document_hash,
        previous_event_hash=previous_event_hash,
        event_hash=event_hash,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def verify_audit_chain(db: Session, record_id: int) -> dict:
    """
    Walk every audit event for a record in order and confirm:
      1. Each event's stored event_hash matches a fresh recomputation.
      2. Each event's previous_event_hash matches the prior event's event_hash
         (or GENESIS_HASH for the first event).

    Returns a dict describing whether the chain is valid, and if not, which
    event first broke the chain.
    """
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.record_id == record_id)
        .order_by(AuditEvent.id.asc())
        .all()
    )

    if not events:
        return {"valid": True, "events_checked": 0, "message": "No audit events yet."}

    expected_previous = GENESIS_HASH
    for event in events:
        recomputed = _hash_event(
            event.record_id,
            event.event_type,
            event.user,
            event.timestamp.isoformat(),
            event.details,
            event.document_hash,
            event.previous_event_hash,
        )

        if event.previous_event_hash != expected_previous:
            return {
                "valid": False,
                "events_checked": len(events),
                "broken_at_event_id": event.id,
                "message": (
                    f"Event #{event.id} ({event.event_type}) has a previous_event_hash "
                    f"that does not match the preceding event's hash. The chain has "
                    f"been broken or reordered."
                ),
            }

        if recomputed != event.event_hash:
            return {
                "valid": False,
                "events_checked": len(events),
                "broken_at_event_id": event.id,
                "message": (
                    f"Event #{event.id} ({event.event_type}) does not match its "
                    f"registered hash. Its stored fields appear to have been modified "
                    f"after creation."
                ),
            }

        expected_previous = event.event_hash

    return {
        "valid": True,
        "events_checked": len(events),
        "message": f"{len(events)} events verified. No inconsistencies detected.",
    }
