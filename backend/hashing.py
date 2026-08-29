"""
hashing.py
SHA-256 fingerprinting for uploaded files, plus PDF text extraction (PyMuPDF).

Design:
- compute_file_hash(): reads raw bytes and hashes them. This is the
  cryptographic fingerprint of the exact file on disk.
- extract_pdf_text(): pulls plain text out of a PDF so we can do a
  human-readable field-by-field comparison between versions. If PyMuPDF is
  unavailable or the file isn't a valid PDF, we fail soft (empty string)
  rather than crashing the whole request.
"""
import hashlib

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:  # pragma: no cover - allows the app to still boot without it
    PYMUPDF_AVAILABLE = False


def compute_file_hash(file_bytes: bytes) -> str:
    """Return the SHA-256 hex digest of the given file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def compute_file_hash_from_path(path: str) -> str:
    with open(path, "rb") as f:
        return compute_file_hash(f.read())


def extract_pdf_text(path: str) -> str:
    """Extract plain text from a PDF using PyMuPDF. Returns '' on any failure."""
    if not PYMUPDF_AVAILABLE:
        return ""
    try:
        doc = fitz.open(path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n".join(text_parts).strip()
    except Exception:
        return ""
