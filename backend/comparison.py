"""
comparison.py
Compares extracted text between two document versions and reports
field-by-field changes. Uses a simple "LABEL: VALUE" line parser, which
works well for the clean synthetic PDFs used in this prototype, and falls
back to a raw line-diff if a document doesn't match that pattern.
"""
import re

SENSITIVE_FIELDS = [
    "PATIENT ID",
    "AGE",
    "EXAMINATION DATE",
    "DIAGNOSIS",
    "FINDING",
    "DOCTOR",
    "MEDICAL FINDING",
]


def _parse_fields(text: str) -> dict:
    """
    Parse lines like 'AGE: 32' into {'AGE': '32'}.
    Keys are uppercased/stripped so matching is forgiving of formatting.
    """
    fields = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = re.match(r"^([A-Za-z /]+?):\s*(.+)$", line)
        if match:
            key = match.group(1).strip().upper()
            value = match.group(2).strip()
            fields[key] = value
    return fields


def compare_texts(old_text: str, new_text: str) -> dict:
    """
    Returns:
      {
        "fields": [ {label, old_value, new_value, changed, sensitive}, ... ],
        "sensitive_changes": [label, ...],
        "raw_line_diff": [ {old, new, changed}, ... ]   # fallback / supplementary view
      }
    """
    old_fields = _parse_fields(old_text)
    new_fields = _parse_fields(new_text)

    all_keys = list(dict.fromkeys(list(old_fields.keys()) + list(new_fields.keys())))

    field_results = []
    sensitive_changes = []
    for key in all_keys:
        old_value = old_fields.get(key, "")
        new_value = new_fields.get(key, "")
        changed = old_value != new_value
        is_sensitive = key in SENSITIVE_FIELDS
        if changed and is_sensitive:
            sensitive_changes.append(key)
        field_results.append({
            "label": key,
            "old_value": old_value,
            "new_value": new_value,
            "changed": changed,
            "sensitive": is_sensitive,
        })

    # Simple raw line diff as a fallback view for documents that don't
    # follow the LABEL: VALUE convention.
    old_lines = [l.strip() for l in old_text.splitlines() if l.strip()]
    new_lines = [l.strip() for l in new_text.splitlines() if l.strip()]
    max_len = max(len(old_lines), len(new_lines))
    raw_line_diff = []
    for i in range(max_len):
        old_line = old_lines[i] if i < len(old_lines) else ""
        new_line = new_lines[i] if i < len(new_lines) else ""
        raw_line_diff.append({
            "old": old_line,
            "new": new_line,
            "changed": old_line != new_line,
        })

    return {
        "fields": field_results,
        "sensitive_changes": sensitive_changes,
        "raw_line_diff": raw_line_diff,
    }
