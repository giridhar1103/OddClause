"""Deal folders written for testing: related documents with known conflicts and known traps.

A trap looks like a conflict and isn't one: a different service, a stated exception, the same period
in other words. Companies and people are invented. `demo` is also the sample set on the site.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table

_BODY = ParagraphStyle("body", fontName="Times-Roman", fontSize=10.5, leading=14.5, spaceAfter=7)
_HEAD = ParagraphStyle("head", parent=_BODY, fontName="Times-Bold", spaceBefore=8, spaceAfter=4)
_TITLE = ParagraphStyle("title", parent=_HEAD, fontSize=15, leading=19, alignment=1, spaceAfter=12)


@dataclass
class Folder:
    name: str
    note: str
    files: dict[str, list]
    # (kind, {file: words that must be quoted}) for every disagreement a careful reader would raise.
    conflicts: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    # Pairs that must not be reported as conflicts.
    traps: list[dict[str, str]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def pdf(blocks: list, footer: str) -> bytes:
    """Blocks: "# title", "## heading", plain text, a list of rows for a table, or "---" for a page break."""
    flow = []
    for b in blocks:
        if isinstance(b, list):
            t = Table([[Paragraph(str(c), _HEAD if i == 0 else _BODY) for c in row] for i, row in enumerate(b)],
                      hAlign="LEFT")
            t.setStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#555555")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP")])
            flow += [t, Spacer(1, 10)]
        elif b == "---":
            flow.append(PageBreak())
        elif b.startswith("# "):
            flow.append(Paragraph(b[2:], _TITLE))
        elif b.startswith("## "):
            flow.append(Paragraph(b[3:], _HEAD))
        else:
            flow.append(Paragraph(b, _BODY))

    def foot(c, d):
        c.setFont("Times-Roman", 8.5)
        c.drawString(72, 40, footer)
        c.drawRightString(letter[0] - 72, 40, f"Page {d.page}")

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=letter, leftMargin=72, rightMargin=72, topMargin=64, bottomMargin=64,
                      title=footer, invariant=1).build(flow, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()


def demo() -> Folder:
    files = {
        "01 Master Services Agreement.pdf": [
            "# Master Services Agreement",
            "This Master Services Agreement (the \"Agreement\") is made on January 12, 2026 between Harbor Lane "
            "Foods, Inc., a Delaware corporation (the \"Client\"), and Brightwell Studio LLC, a New York limited "
            "liability company (the \"Supplier\").",
            "## 1. Services",
            "1.1 The Supplier will provide design, build and hosting services described in statements of work signed "
            "by both parties (each a \"Statement of Work\").",
            "1.2 If this Agreement and a Statement of Work disagree, this Agreement prevails unless the Statement of "
            "Work names the section it changes.",
            "## 2. Fees and payment",
            "2.1 The Client will pay each undisputed invoice within thirty (30) days of receiving it.",
            "2.2 Amounts paid late carry interest of 1.5% per month until paid.",
            "2.3 The Supplier may raise its hourly rates once in each calendar year, by no more than 4%, on sixty (60) "
            "days written notice.",
            "2.4 Travel and other expenses are payable only if the Client approved them in writing in advance.",
            "## 3. Term and ending the agreement",
            "3.1 This Agreement begins on January 12, 2026 and continues for two (2) years. It then renews for one "
            "year at a time unless either party gives ninety (90) days written notice before the renewal date.",
            "3.2 The Client may end this Agreement or any Statement of Work at any time, for any reason, on thirty (30) "
            "days written notice.",
            "3.3 Either party may end this Agreement at once if the other commits a material breach and does not cure "
            "it within fifteen (15) days of written notice.",
            "## 4. Ownership",
            "4.1 All work product created under a Statement of Work belongs to the Client from the moment it is "
            "created. The Supplier assigns to the Client all rights in it.",
            "4.2 Section 4.1 does not apply to the Supplier's existing tools and libraries listed in Exhibit B, which "
            "the Supplier keeps and licenses to the Client for use with the work product.",
            "---",
            "## 5. Confidentiality and data",
            "5.1 Each party will keep the other's confidential information secret during this Agreement and for three "
            "(3) years after it ends.",
            "5.2 The Supplier will tell the Client about any breach of Client data within seventy-two (72) hours of "
            "discovering it.",
            "5.3 The Supplier will store Client data only in the United States.",
            "## 6. Liability and insurance",
            "6.1 Neither party's total liability under this Agreement will exceed the fees paid in the twelve (12) "
            "months before the claim.",
            "6.2 The limit in Section 6.1 does not apply to a breach of confidentiality, for which liability is "
            "limited to $2,000,000.",
            "6.3 The Supplier will carry professional liability insurance of at least $2,000,000 per claim.",
            "## 7. General",
            "7.1 This Agreement is governed by the laws of the State of New York.",
            "7.2 The Supplier may not use subcontractors without the Client's written consent.",
            "Signed on January 12, 2026. Client: Elena Marsh, Chief Operating Officer. Supplier: Tomas Reyes, Managing "
            "Partner."],
        "02 Statement of Work 1 - Website.pdf": [
            "# Statement of Work No. 1",
            "This Statement of Work is made on February 2, 2026 under the Master Services Agreement dated January 12, "
            "2026 between Harbor Lane Foods, Inc. (\"Harbor Lane\") and Brightwell Studio LLC (\"Brightwell\").",
            "## 1. Scope",
            "Brightwell will design and build a new ordering website for Harbor Lane's restaurants. Hosting is not part "
            "of this Statement of Work.",
            "## 2. Schedule",
            "The website will go live on June 30, 2026.",
            "## 3. Fees",
            "Harbor Lane will pay the fixed fees below.",
            [["Phase", "Finish date", "Fee"], ["Design", "March 20, 2026", "$24,000"],
             ["Build", "May 29, 2026", "$61,500"], ["Testing and launch", "June 30, 2026", "$14,500"],
             ["Total", "", "$104,000"]],
            "Invoices are sent at the end of each phase and are payable within forty-five (45) days of receipt.",
            "## 4. Ownership of the work",
            "Brightwell keeps ownership of the website's source code. Harbor Lane receives a licence to use it for as "
            "long as it operates the website.",
            "## 5. People",
            "Brightwell may engage subcontractors for photography and testing at its own choice.",
            "## 6. Ending this Statement of Work",
            "If Harbor Lane ends this Statement of Work before launch, it will pay for work completed up to that date.",
            "Signed on February 2, 2026 for both parties."],
        "03 Statement of Work 2 - Hosting.pdf": [
            "# Statement of Work No. 2",
            "This Statement of Work is made on May 18, 2026 under the Master Services Agreement dated January 12, 2026 "
            "between Harbor Lane Foods, Inc. and Brightwell Studio LLC.",
            "## 1. Scope",
            "Brightwell will host and monitor the ordering website from its launch.",
            "## 2. Fees",
            "Hosting costs $1,850 per month, invoiced on the first day of each month.",
            "Invoices under this Statement of Work are payable within thirty (30) days.",
            "## 3. Service levels",
            "The website will be available 99.9% of each calendar month. Planned maintenance of up to four (4) hours a "
            "month, announced two days ahead, does not count as downtime.",
            "If availability falls below 99.5% in a month, Harbor Lane receives a credit of 10% of that month's fee.",
            "## 4. Data",
            "Customer data will be stored in data centres in the United States and Ireland.",
            "Brightwell will report any breach of customer data to Harbor Lane within five (5) business days.",
            "## 5. Term",
            "Hosting continues for twelve (12) months from launch. Harbor Lane may end hosting on thirty (30) days "
            "written notice.",
            "Further support hours are charged at the rates in Schedule 3.",
            "Signed on May 18, 2026 for both parties."],
        "04 Amendment 1.pdf": [
            "# Amendment No. 1 to the Master Services Agreement",
            "This Amendment is made on August 3, 2026 between Harbor Lane Foods, Inc. and Brightwell Studio LLC. It "
            "changes the Master Services Agreement dated January 12, 2026.",
            "## 1. Late payment",
            "Section 2.2 of the Agreement is deleted and replaced with: \"Amounts paid late carry interest of 1.0% per "
            "month until paid.\" This change applies from August 3, 2026.",
            "## 2. Insurance",
            "The amount of professional liability insurance in Section 6.3 is increased to $3,000,000 per claim.",
            "## 3. Everything else",
            "All other terms of the Agreement stay in force. If this Amendment and the Agreement disagree, this "
            "Amendment prevails.",
            "Signed on August 3, 2026 for both parties."],
        "05 Supplier Security Policy.pdf": [
            "# Brightwell Studio Security Policy",
            "Version 3, approved April 1, 2026. This policy applies to all client work carried out by Brightwell "
            "Studio LLC.",
            "## Access",
            "Staff must use two-factor authentication on every system that holds client data.",
            "## Incidents",
            "The client is told about a data breach within three days of its discovery.",
            "## Backups",
            "Client data is backed up daily. Backups are kept for thirty (30) days and then deleted.",
            "## Confidential information",
            "Confidential client information is protected for five (5) years after a project ends."],
        "06 Invoice 1043.pdf": [
            "# Invoice 1043",
            "From: Brightwell Studio LLC. To: Harbor Lane Foods, Inc. Invoice date: June 5, 2026.",
            "For: Statement of Work No. 1, Build phase, completed May 29, 2026.",
            [["Item", "Amount"], ["Build phase fee", "$61,500"], ["Photography subcontractor", "$3,200"],
             ["Travel", "$840"], ["Total", "$65,540"]],
            "Payment is due within fifteen (15) days of the invoice date.",
            "Late payments carry interest of 1.5% per month."],
    }
    m, s1, s2, am, pol, inv = files
    return Folder(
        "Harbor Lane website project", "A fictional deal folder with six documents that don't quite agree.", files,
        conflicts=[
            ("payment due", {m: "thirty (30) days", s1: "forty-five (45) days"}),
            ("payment due on the invoice", {s1: "forty-five (45) days", inv: "fifteen (15) days"}),
            ("who owns the work", {m: "belongs to the Client", s1: "keeps ownership"}),
            ("subcontractors", {m: "may not use subcontractors", s1: "may engage subcontractors"}),
            ("where data is stored", {m: "only in the United States", s2: "Ireland"}),
            ("breach notice", {m: "seventy-two (72) hours", s2: "five (5) business days"}),
            ("late interest changed", {m: "1.5% per month", am: "1.0% per month"}),
            ("insurance changed", {m: "$2,000,000 per claim", am: "$3,000,000"}),
            ("how long confidentiality lasts", {m: "three (3) years", pol: "five (5) years"}),
            ("total of the fee table", {s1: "$104,000"}),
        ],
        traps=[
            {m: "seventy-two (72) hours", pol: "within three days"},
            {m: "$2,000,000", "": "fees paid in the twelve"},
            {m: "thirty (30) days of receiving", s2: "thirty (30) days"},
            {m: "thirty (30) days written notice", pol: "kept for thirty (30) days"},
            {s1: "$104,000", s2: "$1,850 per month"},
            {m: "two (2) years", s2: "twelve (12) months"},
            {m: "fifteen (15) days of written notice", inv: "fifteen (15) days"},
            {s2: "99.9%", "": "99.5%"},
        ],
        missing=["Exhibit B", "Schedule 3"])


FOLDERS = {"demo": demo}
