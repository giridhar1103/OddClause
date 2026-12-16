"""Findings as files: a self-contained HTML report with pictures of the evidence, and a CSV."""

from __future__ import annotations

import base64
import csv
import io
from datetime import UTC, datetime
from html import escape

from . import ingest, workspace
from .pdf import crop

CSS = """body{font:15px/1.55 Georgia,serif;color:#15171c;max-width:760px;margin:40px auto;padding:0 20px}
h1,h2,h3,table,small,.tag{font-family:system-ui,sans-serif}h1{font-size:26px;margin:0}h2{font-size:18px;margin:34px 0 6px}
h3{font-size:14px;margin:16px 0 4px}small,.tag{color:#5a606c;font-size:13px}section{break-inside:avoid;border-top:1px solid #d5d8de}
img{display:block;width:100%;box-sizing:border-box;border:1px solid #d5d8de;margin:4px 0}mark{background:#cfe2ff}table{border-collapse:collapse;width:100%;font-size:13px}
td,th{text-align:left;border-bottom:1px solid #e4e6ea;padding:5px 8px 5px 0;vertical-align:top}@media print{body{margin:0}}"""


def picture(q: dict) -> str:
    """The evidence as it appears on the page, with its lines marked."""
    if not q["boxes"]:
        return ""
    page, rects = q["boxes"][0]["page"], q["boxes"][0]["rects"]
    top, bottom = max(0, min(r[1] for r in rects) - .025), min(1, max(r[3] for r in rects) + .025)
    try:
        data = crop(ingest.file_of(q["document"]), page, [0.02, top, 0.98, bottom], 1000)
    except Exception:  # noqa: BLE001  (a report without one picture is better than no report)
        return ""
    marks = "".join(
        f'<rect x="{(r[0] - .02) / .96 * 100:.2f}%" y="{(r[1] - top) / (bottom - top) * 100:.2f}%" width="{(r[2] - r[0]) / .96 * 100:.2f}%" '
        f'height="{(r[3] - r[1]) / (bottom - top) * 100:.2f}%" fill="#3b82f6" fill-opacity=".22"/>' for r in rects)
    return ('<div style="position:relative"><img alt="" src="data:image/png;base64,' + base64.b64encode(data).decode()
            + f'"><svg style="position:absolute;inset:4px 0;width:100%;height:calc(100% - 8px)">{marks}</svg></div>')


def html(ws: dict, docs: list[dict], pictures: bool = True) -> str:
    found = workspace.findings(ws["id"])
    out = [f"<!doctype html><html lang=en><meta charset=utf-8><title>{escape(ws['name'])}: findings</title><style>{CSS}</style>",
           f"<h1>{escape(ws['name'])}</h1><p><small>Made on {datetime.now(UTC):%B %-d, %Y}. {len(docs)} document{'s' * (len(docs) != 1)}, {len(found)} finding{'s' * (len(found) != 1)}. "
           "This report explains what the documents say. It is not legal advice.</small></p>",
           "<table><tr><th>Document<th>Type<th>Dated<th>Pages</tr>"]
    out += [f"<tr><td>{escape(d['filename'])}<td>{escape(d['kind'])}<td>{d['dated'] or ''}<td>{d['page_count']}</tr>" for d in docs]
    out.append("</table>")
    checked = {"verified": "Checked twice against the original text", "uncertain": "Needs a person to decide", "computed": "Found by calculation"}
    for n, f in enumerate(found, 1):
        v = f["verified"]
        out.append(f"<section><h2>{n}. {escape(f['title'])}</h2><span class=tag>{escape(f['severity'])}, {escape(f['category'])}. "
                   f"{checked.get(f['verification'], '')}. Review: {escape(f['review'])}.</span><p>{escape(f['explanation'])}</p>")
        rows = [("They agree on", v.get("agree")), ("They differ on", v.get("differ")), ("Parties, conditions and dates", v.get("scope")),
                ("What would settle it", v.get("settle")), ("Their own rule on which prevails", v.get("basis")),
                ("Sum", f"{v['formula']} = {v['result']}" if v.get("formula") else ""), ("Reviewer's note", f["note"])]
        if any(x for _, x in rows):
            out.append("<table>" + "".join(f"<tr><th>{k}<td>{escape(str(x))}</tr>" for k, x in rows if x) + "</table>")
        for q in f["sources"]:
            out.append(f"<h3>{escape(q['side'])} <small>{escape(q['filename'])}, page {q['page']}, {escape(q['stance'])}</small></h3>"
                       + (picture(q) if pictures else "")
                       + f"<p>{escape(q['before'])} <mark>{escape(q['text'])}</mark> {escape(q['after'])}</p>")
        out.append("</section>")
    return "\n".join(out)


def table(ws: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["finding", "severity", "category", "checked", "review", "position", "stance", "document", "page", "quote", "explanation"])

    def safe(v) -> str:
        # A cell starting with one of these would run as a formula in a spreadsheet.
        v = str(v if v is not None else "")
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t") else v

    for f in workspace.findings(ws["id"]):
        for q in f["sources"] or [{}]:
            w.writerow([safe(x) for x in (f["title"], f["severity"], f["category"], f["verification"], f["review"], q.get("side"),
                                          q.get("stance"), q.get("filename"), q.get("page"), q.get("text"), f["explanation"])])
    return buf.getvalue()
