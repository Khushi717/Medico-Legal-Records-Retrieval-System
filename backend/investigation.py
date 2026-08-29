"""
investigation.py
AI Case Search & Audit Investigation Assistant Engine.

Strictly enforces the core architectural principle:
USER -> Natural Language Query -> Structured Query Parser -> Authorization ->
Deterministic Backend Services -> Database/Audit Log/Ledger -> Structured Result ->
AI Response Synthesizer -> USER.

The AI is an investigation interface, not the security or data layer.
"""
import re
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_

import models
from integrity import compute_integrity_report
from audit import append_audit_event

# ---------------------------------------------------------------------------
# Permitted Case Access Map (Mock RBAC Directory)
# ---------------------------------------------------------------------------
# In a full enterprise system, this connects to an identity provider / JWT roles.
USER_ROLE_PERMISSIONS: Dict[str, Dict[str, Any]] = {
    "USER-001": {
        "name": "Dr. A (Lead Investigator)",
        "role": "INVESTIGATOR",
        "organization": "MedLegal-Corp",
        "allowed_cases": ["*"],  # Full access
    },
    "USER-002": {
        "name": "Reviewer B (Auditor)",
        "role": "AUDITOR",
        "organization": "MedLegal-Corp",
        "allowed_cases": ["CASE-001", "CASE-002", "CASE-101", "CASE-102"],
    },
    "USER-RESTRICTED": {
        "name": "Restricted Clerk",
        "role": "CLERK",
        "organization": "External-Org",
        "allowed_cases": ["CASE-001"],  # Only CASE-001, explicitly denied CASE-999 & CASE-101
    },
}


def verify_case_authorization(
    user_id: str,
    role: str,
    organization: str,
    case_id: str
) -> bool:
    """
    Authorization Service: Verify if the current user and role can access the specified case.
    Returns True if allowed, False otherwise.
    """
    if not case_id:
        return True  # General queries validated per case

    # If user ID is in permissions registry
    user_info = USER_ROLE_PERMISSIONS.get(user_id)
    if user_info:
        allowed = user_info.get("allowed_cases", [])
        if "*" in allowed or case_id in allowed:
            return True
        return False

    # Default fallback for demonstration roles
    if role in ("ADMIN", "INVESTIGATOR") and case_id not in ("CASE-999", "RESTRICTED-CASE"):
        return True
    if role == "AUDITOR" and case_id in ("CASE-001", "CASE-002", "CASE-101", "CASE-102"):
        return True

    return False


# ---------------------------------------------------------------------------
# Query Parser (Natural Language -> Structured Query Object)
# ---------------------------------------------------------------------------
def parse_investigation_query(natural_query: str, default_case_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Converts natural language queries into a validated structured query payload.
    Prevents arbitrary SQL generation by mapping inputs to fixed intent fields.
    """
    query_upper = natural_query.upper()

    # Extract case ID using pattern (e.g. CASE-101, CASE-001, CASE-999)
    case_match = re.search(r"CASE-\d+", query_upper)
    case_id = case_match.group(0) if case_match else default_case_id

    # Check for specific record references (e.g. REC-001, REC-005)
    rec_match = re.search(r"REC-\d+", query_upper)
    specific_record_id = rec_match.group(0) if rec_match else None

    request_records = any(kw in query_upper for kw in ["FILE", "RECORD", "DOCUMENT", "ALL", "SHOW", "WHAT"])
    request_audit = any(kw in query_upper for kw in ["AUDIT", "EVENT", "LOG", "HISTORY", "ISSUE", "TRAIL"])
    request_integrity = any(kw in query_upper for kw in ["INTEGRITY", "VERIF", "HASH", "MISMATCH", "TAMPER", "CHECK", "LEDGER", "BLOCKCHAIN"])
    request_timeline = any(kw in query_upper for kw in ["TIMELINE", "CHRONOLOG", "SEQUENCE", "WHAT HAPPENED", "HISTORY"])

    # If query is broad, default all requests to True
    if not (request_records or request_audit or request_integrity or request_timeline):
        request_records = request_audit = request_integrity = request_timeline = True

    return {
        "case_id": case_id,
        "request_records": request_records,
        "request_audit": request_audit,
        "request_integrity": request_integrity,
        "request_timeline": request_timeline,
        "specific_record_id": specific_record_id,
        "intent": "CASE_INVESTIGATION",
        "raw_query": natural_query,
    }


# ---------------------------------------------------------------------------
# Search Services (Records, Audit Events, Ledger Status)
# ---------------------------------------------------------------------------
def search_case_records(db: Session, case_id: str) -> List[Dict[str, Any]]:
    """Retrieve structured metadata for all records associated with a case."""
    records = db.query(models.Record).filter(models.Record.case_id == case_id).all()
    if not records:
        # Also attempt fuzzy search by case prefix or patient ID
        records = db.query(models.Record).filter(
            or_(
                models.Record.case_id.ilike(f"%{case_id}%"),
                models.Record.patient_id.ilike(f"%{case_id}%"),
            )
        ).all()

    result = []
    for r in records:
        cur_version = (
            db.query(models.RecordVersion)
            .filter(models.RecordVersion.record_id == r.id, models.RecordVersion.version_number == r.current_version)
            .first()
        )
        result.append({
            "id": r.id,
            "record_id": f"REC-{r.id:03d}",
            "case_id": r.case_id,
            "patient_id": r.patient_id,
            "record_type": r.record_type,
            "record_date": r.record_date,
            "file_name": r.file_name,
            "current_version": r.current_version,
            "created_by": cur_version.created_by if cur_version else "System",
            "created_at": r.created_at.isoformat() if r.created_at else "",
            "status": r.status,
            "registered_hash": cur_version.sha256_hash if cur_version else None,
        })
    return result


def search_case_audit_events(db: Session, record_ids: List[int]) -> List[Dict[str, Any]]:
    """Retrieve audit events associated with the given record IDs."""
    if not record_ids:
        return []

    events = (
        db.query(models.AuditEvent)
        .filter(models.AuditEvent.record_id.in_(record_ids))
        .order_by(models.AuditEvent.timestamp.asc(), models.AuditEvent.id.asc())
        .all()
    )

    return [
        {
            "id": e.id,
            "record_db_id": e.record_id,
            "record_id": f"REC-{e.record_id:03d}",
            "event_type": e.event_type,
            "user": e.user,
            "timestamp": e.timestamp.isoformat() if e.timestamp else "",
            "details": e.details,
            "document_hash": e.document_hash,
            "event_hash": e.event_hash,
            "previous_event_hash": e.previous_event_hash,
        }
        for e in events
    ]


def verify_case_integrity_and_ledger(db: Session, records_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes integrity verification status and immutable ledger anchors for case records.
    """
    reports = {}
    verified_count = 0
    mismatch_count = 0

    for r_info in records_data:
        rec_obj = db.query(models.Record).filter(models.Record.id == r_info["id"]).first()
        if not rec_obj:
            continue

        rep = compute_integrity_report(db, rec_obj)
        is_verified = rep["verification"].get("verified", False) and rep["risk_score"] < 26

        if is_verified:
            verified_count += 1
            integrity_label = "VERIFIED"
            ledger_status = "CONFIRMED"
        else:
            mismatch_count += 1
            integrity_label = "MISMATCH"
            ledger_status = "REQUIRES_REVIEW"

        # Generate deterministic mock immutable ledger anchor metadata
        raw_tx_string = f"LEDGER-CASE-{rec_obj.case_id}-{r_info['record_id']}-v{rec_obj.current_version}"
        tx_id = "0x" + hashlib.sha256(raw_tx_string.encode("utf-8")).hexdigest()[:40]

        reports[r_info["record_id"]] = {
            "record_id": r_info["record_id"],
            "case_id": rec_obj.case_id,
            "record_type": rec_obj.record_type,
            "integrity_status": integrity_label,
            "risk_score": rep["risk_score"],
            "risk_band": rep["risk_band"],
            "reasons": rep["reasons"],
            "current_hash": rep["verification"].get("current_hash"),
            "registered_hash": rep["verification"].get("registered_hash"),
            "ledger_status": ledger_status,
            "transaction_id": tx_id,
            "registered_timestamp": r_info["created_at"],
            "version_number": rec_obj.current_version,
        }

    return {
        "verified_count": verified_count,
        "mismatch_count": mismatch_count,
        "reports": reports,
    }


# ---------------------------------------------------------------------------
# Audit Issue Classifier & Timeline Builder
# ---------------------------------------------------------------------------
def detect_audit_issues(
    db: Session,
    records_data: List[Dict[str, Any]],
    audit_events: List[Dict[str, Any]],
    integrity_data: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """
    Deterministic rule-based classification of audit and integrity issues.
    The LLM is NOT permitted to declare events suspicious — backend code classifies them.
    """
    issues = []

    # Rule 1: Integrity Check Failed / Hash Mismatch
    for rec_id, rep in integrity_data.get("reports", {}).items():
        if rep["integrity_status"] == "MISMATCH" or rep["risk_score"] >= 26:
            issues.append({
                "record_id": rec_id,
                "event": "VERIFICATION_FAILED",
                "severity": "HIGH" if rep["risk_score"] >= 50 else "MEDIUM",
                "timestamp": rep.get("registered_timestamp", "Recent"),
                "details": f"Integrity check failed ({', '.join(rep['reasons'])}). Risk score: {rep['risk_score']}.",
                "requires_review": True,
            })

    # Rule 2: Audit Event Warnings (INTEGRITY_CHECK_FAILED, ACCESS_DENIED, etc.)
    for ev in audit_events:
        if ev["event_type"] in ("INTEGRITY_CHECK_FAILED", "VERIFICATION_FAILED"):
            # Avoid duplicate if already caught by integrity check
            if not any(i["record_id"] == ev["record_id"] and i["event"] == "VERIFICATION_FAILED" for i in issues):
                issues.append({
                    "record_id": ev["record_id"],
                    "event": "VERIFICATION_FAILED",
                    "severity": "HIGH",
                    "timestamp": ev["timestamp"],
                    "details": f"Failed verification event logged by {ev['user']}: {ev['details']}",
                    "requires_review": True,
                })
        elif ev["event_type"] == "ACCESS_DENIED":
            issues.append({
                "record_id": ev["record_id"],
                "event": "UNAUTHORIZED_ACCESS_ATTEMPT",
                "severity": "HIGH",
                "timestamp": ev["timestamp"],
                "details": f"Unauthorized access attempt by {ev['user']}: {ev['details']}",
                "requires_review": True,
            })
        elif ev["event_type"] == "CORRECTION_REJECTED":
            issues.append({
                "record_id": ev["record_id"],
                "event": "CORRECTION_REJECTED",
                "severity": "MEDIUM",
                "timestamp": ev["timestamp"],
                "details": f"Correction request rejected by {ev['user']}: {ev['details']}",
                "requires_review": True,
            })

    # Rule 3: Pending Correction Requests
    for r in records_data:
        if r.get("status") == "PENDING_CORRECTION":
            issues.append({
                "record_id": r["record_id"],
                "event": "PENDING_CORRECTION_APPROVAL",
                "severity": "LOW",
                "timestamp": r.get("created_at"),
                "details": f"Record {r['record_id']} has a pending correction request requiring administrative approval.",
                "requires_review": True,
            })

    return issues


def generate_case_timeline(
    records_data: List[Dict[str, Any]],
    audit_events: List[Dict[str, Any]],
    integrity_data: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """
    Constructs a unified, chronological case event timeline strictly from actual DB & audit records.
    """
    timeline = []

    # Map audit events to timeline format
    for ev in audit_events:
        timeline.append({
            "timestamp": ev["timestamp"],
            "event_type": ev["event_type"],
            "record_id": ev["record_id"],
            "actor": ev["user"],
            "description": f"{ev['event_type'].replace('_', ' ').title()} on {ev['record_id']}",
            "details": ev["details"],
        })

    # Add ledger confirmation milestones if not already represented
    for rec_id, rep in integrity_data.get("reports", {}).items():
        if rep["ledger_status"] == "CONFIRMED":
            timeline.append({
                "timestamp": rep["registered_timestamp"],
                "event_type": "LEDGER_REGISTERED",
                "record_id": rec_id,
                "actor": "System (Ledger)",
                "description": f"Immutable Ledger entry confirmed for {rec_id}",
                "details": f"Transaction ID: {rep['transaction_id'][:18]}... Hash: {rep['registered_hash'][:16]}...",
            })

    # Sort chronologically by timestamp
    timeline.sort(key=lambda x: str(x.get("timestamp") or ""))
    return timeline


# ---------------------------------------------------------------------------
# AI Explanation Generator (Structured Findings -> Plain Language Synthesis)
# ---------------------------------------------------------------------------
def generate_ai_explanation(
    case_id: str,
    records_data: List[Dict[str, Any]],
    audit_events: List[Dict[str, Any]],
    integrity_data: Dict[str, Any],
    issues: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Generates a structured, evidence-grounded AI explanation based ONLY on backend results.
    Distinguishes FACTS from INTERPRETATIONS.
    Operates offline deterministically without requiring an external API key.
    """
    rec_count = len(records_data)
    ver_count = integrity_data["verified_count"]
    mismatch_count = integrity_data["mismatch_count"]
    audit_count = len(audit_events)
    issue_count = len(issues)

    facts = [
        f"Case {case_id} contains {rec_count} registered record(s).",
        f"{ver_count} of {rec_count} record(s) pass cryptographic SHA-256 integrity verification.",
        f"{mismatch_count} record(s) show an integrity mismatch requiring administrative review.",
        f"{audit_count} tamper-evident audit log event(s) recorded for this case.",
    ]

    interpretations = []

    if mismatch_count > 0:
        mismatched_recs = [
            r_id for r_id, r in integrity_data["reports"].items() if r["integrity_status"] == "MISMATCH"
        ]
        rec_list_str = ", ".join(mismatched_recs)
        interpretations.append(
            f"Integrity check failed for {rec_list_str}. The current document content on disk differs from the registered SHA-256 fingerprint."
        )
        interpretations.append(
            f"Action Required: Review audit history and compare document versions for {rec_list_str} before relying on record content."
        )
    else:
        interpretations.append(
            "All registered record fingerprints match their on-disk files. No unauthorized document modifications detected."
        )

    if issue_count > 0:
        interpretations.append(
            f"{issue_count} notable audit/security item(s) detected by rule-based analysis."
        )

    # Construct complete structured explanation text
    if mismatch_count == 0 and issue_count == 0:
        explanation_text = (
            f"Case **{case_id}** contains **{rec_count} record(s)**. All {ver_count} records pass cryptographic "
            f"SHA-256 hash verification and match their immutable ledger registration. "
            f"There are {audit_count} recorded audit events with no detected integrity issues."
        )
    else:
        explanation_text = (
            f"Case **{case_id}** contains **{rec_count} record(s)** with **{audit_count} audit event(s)**.\n\n"
            f"• **{ver_count} record(s)** match their registered SHA-256 integrity fingerprints.\n"
            f"• **{mismatch_count} record(s)** show an integrity verification mismatch and require review.\n\n"
            f"**Key Findings:** "
            + (" ".join([i["details"] for i in issues]) if issues else "Integrity alerts detected.") + "\n\n"
            f"**Recommendation:** Inspect the affected record(s) and audit history using the evidence links below."
        )

    suggested_actions = []
    for r in records_data:
        r_id = r["record_id"]
        status = integrity_data["reports"].get(r_id, {}).get("integrity_status", "VERIFIED")
        suggested_actions.append({
            "record_id": r_id,
            "db_id": r["id"],
            "type": r["record_type"],
            "status": status,
            "actions": [
                {"label": "View Record", "action": "VIEW_RECORD", "target_id": r["id"]},
                {"label": "View Verification", "action": "VIEW_VERIFY", "target_id": r["id"]},
                {"label": "View Audit History", "action": "VIEW_AUDIT", "target_id": r["id"]},
            ]
        })

    return {
        "explanation": explanation_text,
        "facts": facts,
        "interpretations": interpretations,
        "suggested_actions": suggested_actions,
    }


# ---------------------------------------------------------------------------
# Main Orchestrator Endpoint logic
# ---------------------------------------------------------------------------
def run_investigation(db: Session, request: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main Investigation Handler. Executes the complete deterministic pipeline:
    1. Parse query
    2. Check Authorization
    3. Query records
    4. Retrieve audit events
    5. Compute integrity & ledger status
    6. Classify audit issues
    7. Build timeline
    8. Synthesize AI explanation
    9. Log AI search execution
    """
    user_id = request.get("user_id", "USER-001")
    role = request.get("role", "INVESTIGATOR")
    organization = request.get("organization", "MedLegal-Corp")
    raw_query = request.get("query", "")
    case_id_hint = request.get("case_id")

    # Step 1: Structured Query Parsing
    parsed_query = parse_investigation_query(raw_query, default_case_id=case_id_hint)
    target_case_id = parsed_query["case_id"]

    if not target_case_id:
        # Fallback to CASE-101 if no case ID specified
        target_case_id = "CASE-101"

    # Step 2: Authorization Check (DO NOT bypass backend auth)
    is_authorized = verify_case_authorization(user_id, role, organization, target_case_id)
    if not is_authorized:
        return {
            "case_id": target_case_id,
            "authorized": False,
            "explanation": "Access denied. You are not authorized to access this case.",
            "facts": ["Access denied by Role-Based Access Control policy."],
            "interpretations": ["Unauthorized investigation request rejected."],
            "record_count": 0,
            "verified_count": 0,
            "mismatch_count": 0,
            "records": [],
            "audit_event_count": 0,
            "audit_events": [],
            "audit_issues": [],
            "timeline": [],
            "suggested_actions": [],
        }

    # Step 3: Search Case Records
    records_data = search_case_records(db, target_case_id)
    record_db_ids = [r["id"] for r in records_data]

    if not records_data:
        return {
            "case_id": target_case_id,
            "authorized": True,
            "explanation": f"Case {target_case_id} could not be found or has no registered records.",
            "facts": [f"No database entries exist for case {target_case_id}."],
            "interpretations": ["Verify case ID and search again."],
            "record_count": 0,
            "verified_count": 0,
            "mismatch_count": 0,
            "records": [],
            "audit_event_count": 0,
            "audit_events": [],
            "audit_issues": [],
            "timeline": [],
            "suggested_actions": [],
        }

    # Step 4: Search Audit Events
    audit_events = search_case_audit_events(db, record_db_ids)

    # Step 5: Verify Integrity & Ledger Anchors
    integrity_data = verify_case_integrity_and_ledger(db, records_data)

    # Update record objects in list with integrity status
    for r in records_data:
        rep = integrity_data["reports"].get(r["record_id"], {})
        r["integrity_status"] = rep.get("integrity_status", "VERIFIED")
        r["ledger_status"] = rep.get("ledger_status", "CONFIRMED")
        r["transaction_id"] = rep.get("transaction_id", "")
        r["risk_score"] = rep.get("risk_score", 0)

    # Step 6: Detect Audit Issues
    issues = detect_audit_issues(db, records_data, audit_events, integrity_data)

    # Step 7: Build Chronological Case Timeline
    timeline = generate_case_timeline(records_data, audit_events, integrity_data)

    # Step 8: Generate AI Explanation
    ai_res = generate_ai_explanation(target_case_id, records_data, audit_events, integrity_data, issues)

    # Step 9: Audit Logging (Log AI_SEARCH_EXECUTED)
    for r_db_id in record_db_ids:
        append_audit_event(
            db, r_db_id,
            event_type="AI_SEARCH_EXECUTED",
            user=f"{user_id} ({role})",
            details=f"AI Investigation query run: '{raw_query}' on case {target_case_id}"
        )

    return {
        "case_id": target_case_id,
        "authorized": True,
        "explanation": ai_res["explanation"],
        "facts": ai_res["facts"],
        "interpretations": ai_res["interpretations"],
        "record_count": len(records_data),
        "verified_count": integrity_data["verified_count"],
        "mismatch_count": integrity_data["mismatch_count"],
        "records": records_data,
        "audit_event_count": len(audit_events),
        "audit_events": audit_events,
        "audit_issues": issues,
        "timeline": timeline,
        "suggested_actions": ai_res["suggested_actions"],
    }
