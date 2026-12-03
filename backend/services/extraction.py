"""Document validation, classification, extraction, and CPT code reference."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Tuple

ALLOWED_MAGIC = {
    b"%PDF": "application/pdf",
    b"\x89PNG": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}

CPT_REFERENCE: Dict[str, str] = {
    "29888": "Arthroscopically aided anterior cruciate ligament repair/reconstruction",
    "29881": "Arthroscopy, knee, surgical, with meniscectomy",
    "97110": "Therapeutic exercise",
    "97161": "Physical therapy evaluation, low complexity",
}


def validate_upload(filename: str, content: bytes, max_bytes: int = 10 * 1024 * 1024) -> Tuple[str, str]:
    """Validate file size and magic bytes; return (mime, sha256)."""
    if not content or len(content) > max_bytes:
        raise ValueError("File is empty or exceeds 10 MB limit")
    sha256 = hashlib.sha256(content).hexdigest()
    for magic, mime in ALLOWED_MAGIC.items():
        if content.startswith(magic):
            return mime, sha256
    if filename.lower().endswith(".txt"):
        return "text/plain", sha256
    raise ValueError(f"Unsupported file format for {filename!r}")


def classify_document(filename: str) -> str:
    """Classify document type from filename heuristics."""
    lower = filename.lower()
    if "pt" in lower or "invoice" in lower:
        return "pt_invoice"
    if "mri" in lower or "report" in lower:
        return "mri_report"
    if "estimate" in lower or "surgeon" in lower:
        return "surgeon_estimate"
    if "query" in lower or lower.endswith(".txt"):
        return "user_query"
    return "unknown"


def validate_cpt_code(cpt: str, description: str) -> Dict[str, Any]:
    """Check whether a CPT code exists in the configured reference and matches description."""
    ref = CPT_REFERENCE.get(cpt)
    if not ref:
        return {"cpt": cpt, "valid": False, "reason": "CPT code not in configured reference"}
    desc_lower = description.lower()
    keywords = [w for w in ref.lower().split() if len(w) > 4]
    matched = any(k in desc_lower for k in keywords)
    return {
        "cpt": cpt,
        "valid": matched,
        "reference_description": ref,
        "reason": "Matched" if matched else "Description mismatch with reference",
    }
