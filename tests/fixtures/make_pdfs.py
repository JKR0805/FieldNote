"""Create tiny test PDFs at test time. No binary files are committed."""

from pathlib import Path

import pymupdf


def _png_bytes() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), False)
    pix.set_rect(pix.irect, (120, 120, 120))
    return pix.tobytes("png")


def make_digital(path: Path) -> Path:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 90), "Pressure Limits", fontsize=24)
    p1.insert_text(
        (72, 140), "The pump operates at moderate pressure under normal use.", fontsize=11
    )
    p1.insert_text(
        (72, 200), "Maintenance is required every six months by a technician.", fontsize=11
    )
    p1.insert_text((72, 260), "Table 1 Maximum pressure by model", fontsize=11)
    p2 = doc.new_page()
    p2.insert_text((72, 90), "Second page paragraph about valves and seals in detail.", fontsize=11)
    p2.insert_text((72, 150), "Another paragraph about filters and their replacement.", fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


def make_nested(path: Path) -> Path:
    """Headings at 24 / 18 / 18 / 24 pt, each followed by a body line."""
    doc = pymupdf.open()
    page = doc.new_page()
    y = 80
    for size, text in [
        (24, "Chapter One"),
        (18, "Section A"),
        (18, "Section B"),
        (24, "Chapter Two"),
    ]:
        page.insert_text((72, y), text, fontsize=size)
        page.insert_text((72, y + 30), f"Body text under {text} goes here.", fontsize=11)
        y += 90
    doc.save(str(path))
    doc.close()
    return path


def make_rotated(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), "Landscape table caption text here.", fontsize=11)
    page.insert_text((72, 700), "Bottom of the unrotated page text.", fontsize=11)
    page.set_rotation(90)
    doc.save(str(path))
    doc.close()
    return path


def make_scanned(path: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(pymupdf.Rect(72, 72, 400, 400), stream=_png_bytes())
    doc.save(str(path))
    doc.close()
    return path
