"""Generate the synthetic Sen scenario documents used by the demo."""

from __future__ import annotations

import random
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
INPUTS = ROOT / "inputs"
WIDTH, HEIGHT = 1700, 2200
INK = (33, 43, 55)
BLUE_INK = (44, 67, 104)
PAPER = (250, 248, 241)
SYNTHETIC_LABEL = "SYNTHETIC DEMO DOCUMENT — NOT A REAL RECORD"

INVOICE_LINES = [
    ("label", "Patient: Priya Sen"),
    ("plain", "Clinic: MISSING (not provided in assignment)"),
    ("plain", "Sample service dates (synthetic): 2026-11-25, 2026-11-27, 2026-11-29"),
    ("rule", ""),
    ("label", "Service description"),
    ("plain", "Physical Therapy Evaluation and Therapeutic Exercise"),
    ("small", "No CPT code is stated on this invoice."),
    ("small", "No ICD-10 diagnosis code is stated on this invoice."),
    ("rule", ""),
    ("total", "TOTAL CHARGES: ₹30,000"),
]
INVOICE_NOTES = ["Evaluation + therapeutic exercise", "Codes not recorded on bill"]

ESTIMATE_LINES = [
    ("label", "Patient: Aarav Sen"),
    ("plain", "Treating surgeon: MISSING (not provided in assignment)"),
    ("plain", "Hospital: MISSING (not provided in assignment)"),
    ("rule", ""),
    ("label", "CPT 29888 — Arthroscopically aided ACL reconstruction"),
    ("plain", "Estimated charge: ₹3,50,000"),
    ("rule", ""),
    ("label", "CPT 29881 — Arthroscopy, knee, surgical; with meniscectomy"),
    ("plain", "Estimated charge: ₹1,00,000"),
    ("rule", ""),
    ("total", "ESTIMATED TOTAL: ₹4,50,000"),
]

MRI_REPORT_TEXT = (
    "SYNTHETIC DEMO DOCUMENT — NOT A REAL MEDICAL RECORD\n\n"
    "KNEE MRI REPORT\n\n"
    "Patient: Aarav Sen\n"
    "Report date: Not provided in assignment\n\n"
    "Findings:\n"
    "Complete tear of the anterior cruciate ligament (ACL).\n"
    "Medial meniscus tear.\n\n"
    "No ICD-10 code is supplied in this synthetic report."
)


def _font_path(style: str = "regular") -> Path | None:
    candidates = {
        "regular": [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ],
        "bold": [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ],
        "italic": [
            "/System/Library/Fonts/Supplemental/Arial Italic.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
            "C:/Windows/Fonts/ariali.ttf",
        ],
    }
    return next((Path(p) for p in candidates[style] if Path(p).exists()), None)


def _font(size: int, style: str = "regular") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _font_path(style)
    if path:
        return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _currency_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Return a font with the Indian rupee glyph, which Arial may lack."""
    candidates = (
        "/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "C:/Windows/Fonts/Nirmala.ttf",
    )
    path = next((Path(candidate) for candidate in candidates if Path(candidate).exists()), None)
    return ImageFont.truetype(str(path), size=size) if path else _font(size)


def _draw_text(
    draw: ImageDraw.ImageDraw,
    position: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: tuple[int, int, int],
) -> None:
    """Draw text while falling back for ₹ when the selected font lacks it."""
    if "₹" not in text:
        draw.text(position, text, font=font, fill=fill)
        return

    before, after = text.split("₹", 1)
    x, y = position
    draw.text((x, y), before, font=font, fill=fill)
    x += int(draw.textlength(before, font=font))
    currency_font = _currency_font(font.size if hasattr(font, "size") else 32)
    draw.text((x, y), "₹", font=currency_font, fill=fill)
    x += int(draw.textlength("₹", font=currency_font))
    draw.text((x, y), after, font=font, fill=fill)


def _draw_document(
    output: Path,
    heading: str,
    lines: list[tuple[str, str]],
    seed: int,
    handwritten: list[str] | None = None,
    image_format: str = "PNG",
) -> None:
    rng = random.Random(seed)
    image = Image.new("RGB", (WIDTH, HEIGHT), (224, 222, 214))
    paper = Image.new("RGB", (WIDTH - 150, HEIGHT - 130), PAPER)
    paper_draw = ImageDraw.Draw(paper)

    # Thin frame and quiet header decoration keep the test documents legible.
    paper_draw.rectangle((30, 30, paper.width - 30, paper.height - 30), outline=(185, 188, 187), width=3)
    paper_draw.rectangle((65, 65, paper.width - 65, 245), fill=(236, 241, 241))
    paper_draw.text((100, 92), SYNTHETIC_LABEL, font=_font(32, "bold"), fill=(130, 47, 47))
    paper_draw.text((100, 155), heading, font=_font(48, "bold"), fill=INK)

    y = 300
    for kind, text in lines:
        if kind == "rule":
            paper_draw.line((95, y + 12, paper.width - 95, y + 12), fill=(188, 194, 196), width=2)
            y += 42
            continue
        style = "bold" if kind == "label" else "regular"
        color = INK
        if kind == "small":
            size, color = 28, (83, 92, 99)
        elif kind == "total":
            size, style, color = 44, "bold", (26, 90, 69)
        else:
            size = 36
        _draw_text(paper_draw, (105, y), text, _font(size, style), color)
        y += 76 if kind != "small" else 62

    if handwritten:
        y += 55
        paper_draw.rounded_rectangle((85, y - 18, paper.width - 85, y + 260), radius=18, outline=(126, 137, 153), width=3)
        paper_draw.text((110, y), "Billing administrator notes:", font=_font(28, "bold"), fill=(90, 99, 108))
        y += 54
        for note in handwritten:
            paper_draw.text((128, y), note, font=_font(38, "italic"), fill=BLUE_INK)
            y += 58

    # Add faint, deterministic folds and edge shadows to simulate a handled scan.
    overlay = Image.new("RGBA", paper.size, (0, 0, 0, 0))
    fold = ImageDraw.Draw(overlay)
    for x in (rng.randint(260, 430), rng.randint(940, 1160)):
        fold.line((x - 14, 0, x + 10, paper.height), fill=(78, 73, 61, 15), width=22)
        fold.line((x + 6, 0, x + 24, paper.height), fill=(255, 255, 255, 48), width=4)
    for y_fold in (710, 1560):
        offset = rng.randint(-45, 45)
        fold.line((0, y_fold, paper.width, y_fold + offset), fill=(80, 74, 61, 13), width=18)
        fold.line((0, y_fold + 8, paper.width, y_fold + offset + 8), fill=(255, 255, 255, 40), width=3)
    paper = Image.alpha_composite(paper.convert("RGBA"), overlay).convert("RGB")

    angle = rng.choice([-0.45, -0.3, 0.35, 0.5])
    paper = paper.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=PAPER)
    image.paste(paper, (75, 65))

    if image_format == "JPEG":
        image.save(output, format="JPEG", quality=88, optimize=True)
    else:
        image.save(output, format="PNG", optimize=True)


def generate_invoice() -> Path:
    output = INPUTS / "priya_pt_invoice.png"
    _draw_document(
        output,
        "PHYSICAL THERAPY INVOICE",
        INVOICE_LINES,
        seed=303,
        handwritten=INVOICE_NOTES,
    )
    return output


def generate_estimate() -> Path:
    output = INPUTS / "surgeon_estimate.jpg"
    _draw_document(
        output,
        "SURGEON'S PROCEDURE ESTIMATE",
        ESTIMATE_LINES,
        seed=812,
        image_format="JPEG",
    )
    return output


def generate_mri_report() -> Path:
    output = INPUTS / "aarav_mri_report.pdf"
    document = fitz.open()
    page = document.new_page(width=595, height=842)
    font_path = _font_path("regular")
    font_name = "ArialEmbedded" if font_path else "helv"
    font_file = str(font_path) if font_path else None
    page.insert_textbox(
        fitz.Rect(52, 48, 543, 790),
        MRI_REPORT_TEXT,
        fontsize=13,
        lineheight=1.6,
        fontname=font_name,
        fontfile=font_file,
        color=(0.12, 0.17, 0.23),
    )
    document.save(output, garbage=4, deflate=True, no_new_id=True)
    document.close()
    return output


def main() -> None:
    INPUTS.mkdir(parents=True, exist_ok=True)
    generated = [generate_invoice(), generate_mri_report(), generate_estimate()]
    for path in generated:
        print("Generated {} ({} bytes)".format(path.relative_to(ROOT.parent), path.stat().st_size))


if __name__ == "__main__":
    main()
