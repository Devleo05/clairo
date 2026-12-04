"""Generate the synthetic Sen scenario documents used by the demo."""

from __future__ import annotations

import math
import random
from pathlib import Path

import fitz
from PIL import Image, ImageDraw, ImageFont
from PIL import ImageEnhance, ImageFilter


ROOT = Path(__file__).resolve().parent
INPUTS = ROOT / "inputs"
WIDTH, HEIGHT = 1700, 2200
INK = (33, 43, 55)
BLUE_INK = (44, 67, 104)
PAPER = (250, 248, 241)
SYNTHETIC_LABEL = "SYNTHETIC DEMO DOCUMENT — NOT A REAL RECORD"
HANDWRITING_LABEL = "Billing administrator notes (simulated handwriting):"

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


def _draw_simulated_handwriting(
    image: Image.Image,
    position: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    rng: random.Random,
) -> None:
    """Render visibly synthetic handwritten-style notes with mild baseline variation."""
    x, y = position
    for character in text:
        glyph = Image.new("RGBA", (font.size * 2, font.size * 2), (0, 0, 0, 0))
        glyph_draw = ImageDraw.Draw(glyph)
        glyph_draw.text((font.size // 2, font.size // 3), character, font=font, fill=(*BLUE_INK, 255))
        glyph = glyph.rotate(rng.uniform(-4.0, 4.0), resample=Image.Resampling.BICUBIC, expand=False)
        image.paste(glyph, (x, y + rng.randint(-3, 3)), glyph)
        x += max(8, int(ImageDraw.Draw(glyph).textlength(character, font=font))) + rng.randint(-1, 2)


def _apply_scan_texture(image: Image.Image, rng: random.Random) -> Image.Image:
    """Add subtle, deterministic grain, uneven illumination, and scanner softness."""
    width, height = image.size
    noise_width, noise_height = max(1, width // 4), max(1, height // 4)
    noise = bytes(rng.randint(0, 255) for _ in range(noise_width * noise_height))
    grain = Image.frombytes("L", (noise_width, noise_height), noise).resize(
        image.size, Image.Resampling.BICUBIC
    )
    grain = grain.point(lambda value: 124 + value * 8 // 255).convert("RGB")
    image = Image.blend(image, grain, 0.13)

    # A very slight darkening toward the edges imitates a flatbed scan's uneven contact.
    shade = Image.new("L", (width, height), 255)
    shade_draw = ImageDraw.Draw(shade)
    for inset, gray in ((0, 247), (18, 251), (42, 254)):
        shade_draw.rectangle((inset, inset, width - inset - 1, height - inset - 1), outline=gray, width=24)
    image = Image.composite(image, Image.new("RGB", image.size, (248, 247, 241)), shade)
    return ImageEnhance.Contrast(image.filter(ImageFilter.GaussianBlur(radius=0.25))).enhance(0.98)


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
        paper_draw.rounded_rectangle((85, y - 18, paper.width - 85, y + 300), radius=18, outline=(126, 137, 153), width=3)
        paper_draw.text((110, y), HANDWRITING_LABEL, font=_font(28, "bold"), fill=(90, 99, 108))
        y += 54
        for note in handwritten:
            _draw_simulated_handwriting(paper, (128, y), note, _font(38, "italic"), rng)
            y += 58

    # Add faint, deterministic folds and edge shadows to simulate a handled scan.
    overlay = Image.new("RGBA", paper.size, (0, 0, 0, 0))
    fold = ImageDraw.Draw(overlay)
    for x in (rng.randint(260, 430), rng.randint(940, 1160)):
        phase = rng.uniform(0, 6.28)
        points = [(x + int(24 * math.sin(y / 280 + phase)), y)
                  for y in range(0, paper.height, 55)]
        fold.line(points, fill=(78, 73, 61, 10), width=17, joint="curve")
        fold.line([(px + 10, py) for px, py in points], fill=(255, 255, 255, 27), width=3, joint="curve")
    for y_fold in (710, 1560):
        phase = rng.uniform(0, 6.28)
        points = [(x, y_fold + int(24 * math.sin(x / 310 + phase)))
                  for x in range(0, paper.width, 55)]
        fold.line(points, fill=(80, 74, 61, 9), width=14, joint="curve")
        fold.line([(px, py + 8) for px, py in points], fill=(255, 255, 255, 23), width=3, joint="curve")
    paper = Image.alpha_composite(paper.convert("RGBA"), overlay).convert("RGB")

    angle = rng.choice([-0.45, -0.3, 0.35, 0.5])
    paper = paper.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=PAPER)
    image.paste(paper, (75, 65))
    image = _apply_scan_texture(image, rng)

    if image_format == "JPEG":
        image.save(output, format="JPEG", quality=88, optimize=True)
    else:
        image.save(output, format="PNG", optimize=True)


def generate_invoice(output_dir: Path = INPUTS) -> Path:
    output = output_dir / "priya_pt_invoice.png"
    _draw_document(
        output,
        "PHYSICAL THERAPY INVOICE",
        INVOICE_LINES,
        seed=303,
        handwritten=INVOICE_NOTES,
    )
    return output


def generate_estimate(output_dir: Path = INPUTS) -> Path:
    output = output_dir / "surgeon_estimate.jpg"
    _draw_document(
        output,
        "SURGEON'S PROCEDURE ESTIMATE",
        ESTIMATE_LINES,
        seed=812,
        image_format="JPEG",
    )
    return output


def generate_mri_report(output_dir: Path = INPUTS) -> Path:
    output = output_dir / "aarav_mri_report.pdf"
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


def generate_documents(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    return [
        generate_invoice(output_dir),
        generate_mri_report(output_dir),
        generate_estimate(output_dir),
    ]


def main() -> None:
    generated = generate_documents(INPUTS)
    for path in generated:
        print("Generated {} ({} bytes)".format(path.relative_to(ROOT.parent), path.stat().st_size))


if __name__ == "__main__":
    main()
