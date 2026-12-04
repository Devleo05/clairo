"""Document validation, classification, extraction, and CPT code reference."""

from __future__ import annotations

import hashlib
import io
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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

OCR_CONFIDENCE_THRESHOLD = 60.0
MAX_OCR_ATTEMPTS = 2
_OCR_AMOUNT_LABEL = re.compile(r"(?:TOTAL\s+CHARGES|ESTIMATED\s+TOTAL|ESTIMATED\s+CHARGE)", re.IGNORECASE)
_OCR_AMOUNT_VALUE = re.compile(r"(?<!\d)(\d{1,3}(?:,\d{2,3})+|\d+)(?!\d)")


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
    required_terms = {
        "29888": (("acl", "anterior cruciate ligament"), ("reconstruction", "repair")),
        "29881": (("arthroscopy",), ("meniscectomy",)),
        "97110": (("therapeutic",), ("exercise",)),
        "97161": (("physical therapy",), ("evaluation",), ("low complexity",)),
    }
    matched = all(any(term in desc_lower for term in alternatives) for alternatives in required_terms[cpt])
    return {
        "cpt": cpt,
        "valid": matched,
        "reference_description": ref,
        "reason": "Matched" if matched else "Description mismatch with reference",
    }


def preprocess_image(image_source: Any) -> Any:
    """Normalize a scan for OCR, applying EXIF orientation, contrast, and denoising."""
    try:
        from PIL import Image, ImageFilter, ImageOps
    except ImportError as exc:
        raise RuntimeError("Pillow is not installed; image preprocessing is unavailable") from exc

    try:
        if isinstance(image_source, (bytes, bytearray)):
            image = Image.open(io.BytesIO(image_source))
        else:
            image = image_source.copy()
        image = ImageOps.exif_transpose(image).convert("L")
        image = ImageOps.autocontrast(image)
        return image.filter(ImageFilter.MedianFilter(size=3))
    except Exception as exc:
        raise ValueError("Image data could not be decoded") from exc


def _tesseract_module() -> Tuple[Optional[Any], Optional[str]]:
    """Load pytesseract and verify its configured executable is available."""
    try:
        import pytesseract
    except ImportError:
        return None, "pytesseract Python dependency is not installed"

    executable = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    if not (Path(executable).is_file() or shutil.which(executable)):
        return None, "Tesseract executable is not installed or is not on PATH"
    return pytesseract, None


def _run_tesseract(image: Any, config: str = "--psm 6") -> Dict[str, Any]:
    """Run one bounded OCR call and return its text and mean word confidence."""
    pytesseract, unavailable_reason = _tesseract_module()
    if pytesseract is None:
        raise FileNotFoundError(unavailable_reason or "Tesseract is unavailable")

    data = pytesseract.image_to_data(
        image,
        config=config,
        output_type=pytesseract.Output.DICT,
        timeout=10,
    )
    lines: Dict[Tuple[int, int, int], List[Dict[str, Any]]] = {}
    confidences = []
    for index, (value, raw_confidence) in enumerate(zip(data.get("text", []), data.get("conf", []))):
        word = str(value).strip()
        if word:
            key = (
                int(data.get("block_num", [0] * len(data.get("text", [])))[index]),
                int(data.get("par_num", [0] * len(data.get("text", [])))[index]),
                int(data.get("line_num", [index] * len(data.get("text", [])))[index]),
            )
            lines.setdefault(key, []).append({
                "word": word,
                "left": int(data.get("left", [0] * len(data.get("text", [])))[index]),
                "top": int(data.get("top", [0] * len(data.get("text", [])))[index]),
                "width": int(data.get("width", [0] * len(data.get("text", [])))[index]),
                "height": int(data.get("height", [0] * len(data.get("text", [])))[index]),
            })
        try:
            confidence = float(raw_confidence)
        except (TypeError, ValueError):
            continue
        if confidence >= 0:
            confidences.append(confidence)
    mean_confidence = sum(confidences) / len(confidences) if confidences else None
    text_lines = []
    amount_regions = []
    occurrences: Dict[str, int] = {}
    for entries in lines.values():
        words = [entry["word"] for entry in entries]
        line = " ".join(words)
        text_lines.append(line)
        label_match = _OCR_AMOUNT_LABEL.search(line)
        if not label_match:
            continue
        label = re.sub(r"\s+", " ", label_match.group(0)).lower()
        occurrence = occurrences.get(label, 0)
        occurrences[label] = occurrence + 1
        cursor = 0
        for entry in entries:
            start = line.find(entry["word"], cursor)
            cursor = start + len(entry["word"])
            if start < label_match.end():
                continue
            if _OCR_AMOUNT_VALUE.fullmatch(entry["word"].lstrip("=₹$")):
                amount_regions.append({
                    "key": "{}:{}".format(label, occurrence),
                    "left": entry["left"],
                    "top": entry["top"],
                    "width": entry["width"],
                    "height": entry["height"],
                })
                break
    return {
        "text": "\n".join(text_lines),
        "confidence": mean_confidence,
        "amount_regions": amount_regions,
    }


def _ocr_amount_crop(image: Any, region: Dict[str, Any]) -> Optional[int]:
    """Read a labelled amount token in isolation, excluding surrounding text."""
    try:
        import pytesseract
        left = max(0, int(region["left"]) - 4)
        top = max(0, int(region["top"]) - 8)
        right = min(image.width, int(region["left"] + region["width"]) + 6)
        bottom = min(image.height, int(region["top"] + region["height"]) + 8)
        crop = image.crop((left, top, right, bottom))
        crop = crop.resize((max(1, crop.width * 4), max(1, crop.height * 4)))
        text = pytesseract.image_to_string(
            crop,
            config="--psm 7 -c tessedit_char_whitelist=0123456789,",
            timeout=10,
        )
    except Exception:
        return None
    match = _OCR_AMOUNT_VALUE.search(text)
    return int(match.group(1).replace(",", "")) if match else None


def _labelled_amounts(text: str) -> Dict[str, Dict[str, Any]]:
    """Read numeric candidates on labelled total/charge lines for OCR cross-checks."""
    amounts: Dict[str, Dict[str, Any]] = {}
    occurrences: Dict[str, int] = {}
    for line in text.splitlines():
        label_match = _OCR_AMOUNT_LABEL.search(line)
        if not label_match:
            continue
        label = re.sub(r"\s+", " ", label_match.group(0)).lower()
        occurrence = occurrences.get(label, 0)
        occurrences[label] = occurrence + 1
        value_match = _OCR_AMOUNT_VALUE.search(line[label_match.end():])
        if not value_match:
            continue
        amounts["{}:{}".format(label, occurrence)] = {
            "label": label,
            "value_rupees": int(value_match.group(1).replace(",", "")),
            "text": line.strip(),
        }
    return amounts


def _amount_conflicts(candidates: Dict[str, Dict[str, Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Return labelled amounts for which independent OCR passes disagree."""
    keys = set().union(*(values.keys() for values in candidates.values())) if candidates else set()
    conflicts = []
    for key in sorted(keys):
        observations = [
            {"method": method, **values[key]}
            for method, values in candidates.items()
            if key in values
        ]
        values = {item["value_rupees"] for item in observations}
        if len(values) > 1:
            conflicts.append({"label": observations[0]["label"], "candidates": observations})
    return conflicts


def _ocr_image(image_source: Any, filename: str, page_number: int) -> Dict[str, Any]:
    """OCR an image with at most one enhanced retry and explicit failure states."""
    _, unavailable_reason = _tesseract_module()
    base = {
        "page_number": page_number,
        "method": "tesseract",
        "source": filename,
        "confidence": None,
        "attempts": 0,
        "text": "",
    }
    if unavailable_reason:
        return {**base, "status": "unavailable", "reason": unavailable_reason}

    try:
        from PIL import Image

        prepared = preprocess_image(image_source)
    except ImportError as exc:
        return {**base, "status": "unavailable", "reason": str(exc)}
    except ValueError as exc:
        return {**base, "status": "error", "reason": str(exc)}

    candidate: Dict[str, Any] = {"text": "", "confidence": None}
    amount_conflicts: List[Dict[str, Any]] = []
    try:
        for attempt in range(MAX_OCR_ATTEMPTS):
            candidate = _run_tesseract(prepared)
            base["attempts"] = attempt + 1
            base["text"] = str(candidate.get("text", "")).strip()
            base["confidence"] = candidate.get("confidence")
            if base["text"] and (
                base["confidence"] is None
                or float(base["confidence"]) >= OCR_CONFIDENCE_THRESHOLD
            ):
                break
            if attempt + 1 < MAX_OCR_ATTEMPTS:
                prepared = prepared.point(lambda pixel: 255 if pixel >= 170 else 0)
        if _labelled_amounts(base["text"]):
            try:
                from PIL import ImageEnhance

                contrast_text = _run_tesseract(
                    ImageEnhance.Contrast(preprocess_image(image_source)).enhance(2.0),
                    config="--psm 6",
                ).get("text", "")
                sparse_text = _run_tesseract(preprocess_image(image_source), config="--psm 11").get("text", "")
                candidate_amounts = {
                    "default": _labelled_amounts(base["text"]),
                    "high_contrast": _labelled_amounts(contrast_text),
                    "sparse_text": _labelled_amounts(sparse_text),
                }
                crop_amounts = {}
                for region in candidate.get("amount_regions", []):
                    amount = _ocr_amount_crop(preprocess_image(image_source), region)
                    if amount is not None:
                        crop_amounts[region["key"]] = {
                            "label": region["key"].rsplit(":", 1)[0],
                            "value_rupees": amount,
                            "text": str(amount),
                        }
                candidate_amounts["currency_crop"] = crop_amounts
                amount_conflicts = _amount_conflicts(candidate_amounts)
            except Exception as exc:
                return {**base, "status": "error", "reason": "OCR amount cross-check failed: {}".format(exc)}
    except (FileNotFoundError, OSError) as exc:
        return {**base, "status": "unavailable", "reason": str(exc)}
    except Exception as exc:
        return {**base, "status": "error", "reason": "Tesseract OCR failed: {}".format(exc)}

    if not base["text"]:
        return {**base, "status": "error", "reason": "OCR returned no text"}
    confidence_review = (
        base["confidence"] is not None
        and float(base["confidence"]) < OCR_CONFIDENCE_THRESHOLD
    )
    status = "needs_review" if confidence_review or amount_conflicts else "extracted"
    reason = (
        "Independent OCR passes disagree on a labelled amount; verify it before calculation"
        if amount_conflicts
        else ("OCR confidence requires human verification" if confidence_review else None)
    )
    return {**base, "status": status, "reason": reason, "amount_conflicts": amount_conflicts}


def _aggregate_result(
    filename: str,
    mime_type: str,
    pages: List[Dict[str, Any]],
    status: Optional[str] = None,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    statuses = {page.get("status") for page in pages}
    if status is None:
        if "unavailable" in statuses:
            status = "unavailable"
        elif "error" in statuses:
            status = "error"
        elif "needs_review" in statuses:
            status = "needs_review"
        else:
            status = "extracted"
    text = "\n".join(page["text"] for page in pages if page.get("text"))
    confidences = [
        float(page["confidence"])
        for page in pages
        if page.get("confidence") is not None
    ]
    return {
        "filename": filename,
        "document_type": classify_document(filename),
        "mime_type": mime_type,
        "status": status,
        "text": text,
        "pages": pages,
        "confidence": sum(confidences) / len(confidences) if confidences else None,
        "reason": reason or next(
            (page.get("reason") for page in pages if page.get("reason")), None
        ),
    }


def extract_document_text(filename: str, content: bytes) -> Dict[str, Any]:
    """Extract searchable PDF text or OCR images/scanned PDF pages without false success."""
    try:
        mime_type, _ = validate_upload(filename, content)
    except ValueError as exc:
        return _aggregate_result(filename, "application/octet-stream", [], "invalid", str(exc))

    if mime_type == "text/plain":
        try:
            text = content.decode("utf-8").strip()
        except UnicodeDecodeError:
            return _aggregate_result(filename, mime_type, [], "invalid", "Text input is not UTF-8")
        if not text:
            return _aggregate_result(filename, mime_type, [], "error", "Text input is empty")
        return _aggregate_result(
            filename,
            mime_type,
            [{"page_number": 1, "source": filename, "method": "text", "text": text,
              "confidence": None, "status": "extracted", "attempts": 0}],
        )

    if mime_type == "application/pdf":
        try:
            import fitz
        except ImportError:
            return _aggregate_result(
                filename, mime_type, [], "unavailable", "PyMuPDF is not installed"
            )
        try:
            document = fitz.open(stream=content, filetype="pdf")
        except Exception as exc:
            return _aggregate_result(filename, mime_type, [], "invalid", "PDF could not be opened: {}".format(exc))
        pages = []
        try:
            for index, page in enumerate(document):
                page_number = index + 1
                page_text = page.get_text("text").strip()
                if page_text:
                    pages.append({
                        "page_number": page_number,
                        "source": filename,
                        "method": "native_pdf",
                        "text": page_text,
                        "confidence": None,
                        "status": "extracted",
                        "attempts": 0,
                        "reason": None,
                    })
                    continue
                try:
                    from PIL import Image
                except ImportError:
                    pages.append({
                        "page_number": page_number,
                        "source": filename,
                        "method": "tesseract",
                        "text": "",
                        "confidence": None,
                        "status": "unavailable",
                        "attempts": 0,
                        "reason": "Pillow is not installed; scanned PDF OCR is unavailable",
                    })
                    continue
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                pages.append(_ocr_image(image, filename, page_number))
        finally:
            document.close()
        if not pages:
            return _aggregate_result(filename, mime_type, [], "error", "PDF contains no pages")
        return _aggregate_result(filename, mime_type, pages)

    if mime_type == "image/png" or mime_type == "image/jpeg":
        try:
            return _aggregate_result(
                filename, mime_type, [_ocr_image(content, filename, 1)]
            )
        except RuntimeError as exc:
            return _aggregate_result(filename, mime_type, [], "unavailable", str(exc))

    return _aggregate_result(filename, mime_type, [], "unsupported", "Unsupported document type")
