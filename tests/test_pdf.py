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


def test_page_numbers_go_even_from_two_pages(tmp_path):
    text = pdf.parse(make(tmp_path / "two.pdf", 2)).text
    assert "Page 1" not in text and "Page 2" not in text and text.count("Notice.") == 2


def test_friendly_errors(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.7 nonsense")
    with pytest.raises(pdf.PdfError, match="could not be opened"):
        pdf.parse(bad)
    with pytest.raises(pdf.PdfError, match="The limit is"):
        pdf.parse(make(tmp_path / "long.pdf", settings.max_pages + 1))
    with pytest.raises(pdf.PdfError, match="No readable text"):
        blank = canvas.Canvas(str(tmp_path / "empty.pdf"))
        blank.drawString(72, 700, "Hi")
        blank.save()
        pdf.parse(tmp_path / "empty.pdf")


def test_a_short_page_is_still_a_document(tmp_path):
    c = canvas.Canvas(str(tmp_path / "short.pdf"))
    c.drawString(72, 700, "Rated output: 2,400 cans per hour. Electrical supply: 400 V.")
    c.save()
    assert "400 V" in pdf.parse(tmp_path / "short.pdf").text


@pytest.mark.skipif(not shutil.which("tesseract"), reason="needs tesseract")
def test_scanned_page_is_read_with_positions(tmp_path):
    doc = pdfium.PdfDocument(make(tmp_path / "a.pdf", 1))
    image = doc[0].render(scale=200 / 72).to_pil().convert("RGB")
    image.save(tmp_path / "scan.pdf", resolution=200)
    p = pdf.parse(tmp_path / "scan.pdf")
    assert p.ocr_pages == 1
    at = p.text.index("sixty")
    assert pdf.boxes_for([(x.start, x.end, x.runs) for x in p.pages[0].lines], at, at + 5)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_boxes_follow_rotation_and_cropping(tmp_path, turn):
    """The box for a word must cover dark pixels where the word is drawn, whatever the page does."""
    doc = pdfium.PdfDocument(make(tmp_path / "a.pdf", 1))
    doc[0].set_rotation(turn)
    doc[0].set_cropbox(50, 500, 560, 780)
    doc.save(tmp_path / "t.pdf")
    p = pdf.parse(tmp_path / "t.pdf")
    at = p.text.index("signature")
    (x0, y0, x1, y1), = pdf.boxes_for([(x.start, x.end, x.runs) for x in p.pages[0].lines],
                                      at, at + 9)
    image = pdfium.PdfDocument(tmp_path / "t.pdf")[0].render(scale=2).to_pil().convert("L")
    w, h = image.size
    inside = image.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    assert inside.getextrema()[0] < 90
    assert (x1 - x0) * w > 20 or (y1 - y0) * h > 20


def test_table_cells_know_their_labels_and_place(tmp_path):
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table
    rows = [["Phase", "Due", "Fee"], ["Design", "March 1, 2026", "$12,000"],
            ["Build", "June 1, 2026", "$48,500"]]
    table = Table(rows, colWidths=[150, 150, 100])
    table.setStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)])
    doc = SimpleDocTemplate(str(tmp_path / "t.pdf"), pagesize=letter)
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph
    body = getSampleStyleSheet()["BodyText"]
    doc.build([Paragraph("The fees below are payable under this agreement. " * 6, body), table])
    p = pdf.parse(tmp_path / "t.pdf")
    cell = next(c for c in p.cells if c.text == "$48,500")
    assert (cell.row_label, cell.col_label) == ("Build", "Fee")
    assert p.text[cell.start:cell.end] == "$48,500"
    words = pdf.boxes_for([(x.start, x.end, x.runs) for x in p.pages[0].lines], cell.start,
                          cell.end)[0]
    assert cell.box[0] <= words[0] and words[2] <= cell.box[2]
    assert pdf.words_in([(x.start, x.end, x.runs) for x in p.pages[0].lines],
                        list(cell.box)) == (cell.start, cell.end)


def test_many_pages_at_once(tmp_path):
    """A browser asks for several pages together, while another file may be being read."""
    from concurrent.futures import ThreadPoolExecutor
    path = make(tmp_path / "a.pdf", 6)
    with ThreadPoolExecutor(8) as pool:
        pictures = [pool.submit(pdf.render, path, 1 + i % 6, 400 + 100 * (i % 3)) for i in range(40)]
        texts = [pool.submit(pdf.parse, path) for _ in range(4)]
        assert all(len(f.result(timeout=30)) > 500 for f in pictures)
        assert len({f.result(timeout=30).text for f in texts}) == 1
