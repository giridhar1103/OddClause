import shutil

import pypdfium2 as pdfium
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from clauselight import pdf
from clauselight.config import settings

LINES = ["1. Term. This agreement lasts two years from the date of signature below.",
         "2. Notice. Either party may end it on sixty days written notice to the other.",
         "3. Law. The laws of the State of New York govern this agreement in all respects."]


def make(path, pages=4, lines=LINES):
    c = canvas.Canvas(str(path), pagesize=letter)
    for n in range(1, pages + 1):
        c.drawString(72, 750, "ACME CORP CONFIDENTIAL")
        for i, line in enumerate(lines):
            c.drawString(72, 700 - 40 * i, f"{line} Copy {'abcdefgh'[n % 8]}.")
        c.drawString(300, 40, f"Page {n} of {pages}")
        c.showPage()
    c.save()
    return path


def test_text_boxes_and_furniture(tmp_path):
    p = pdf.parse(make(tmp_path / "a.pdf"))
    assert len(p.pages) == 4 and p.ocr_pages == 0
    assert "CONFIDENTIAL" not in p.text and "Page 1" not in p.text
    at = p.text.index("sixty days")
    page = p.pages[0]
    (x0, y0, x1, y1), = pdf.boxes_for([(x.start, x.end, x.runs) for x in page.lines], at, at + 10)
    # "sixty days" sits mid-line, on the second line of text, 132 points from the top of the page.
    assert 0.3 < x0 < x1 < 0.6
    assert y0 < 132 / 792 < y1 + 0.01


def test_friendly_errors(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.7 nonsense")
    with pytest.raises(pdf.PdfError, match="could not be opened"):
        pdf.parse(bad)
    with pytest.raises(pdf.PdfError, match="The limit is"):
        pdf.parse(make(tmp_path / "long.pdf", settings.max_pages + 1))
    with pytest.raises(pdf.PdfError, match="No readable text"):
        pdf.parse(make(tmp_path / "empty.pdf", 1, ["Hi"]))


@pytest.mark.skipif(not shutil.which("tesseract"), reason="needs tesseract")
def test_scanned_page_is_read_with_positions(tmp_path):
    doc = pdfium.PdfDocument(make(tmp_path / "a.pdf", 1))
    image = doc[0].render(scale=200 / 72).to_pil().convert("RGB")
    image.save(tmp_path / "scan.pdf", resolution=200)
    p = pdf.parse(tmp_path / "scan.pdf")
    assert p.ocr_pages == 1
    at = p.text.index("sixty")
    assert pdf.boxes_for([(x.start, x.end, x.runs) for x in p.pages[0].lines], at, at + 5)
