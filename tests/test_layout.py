"""Layout analysis and the statements taken from a document, both without a model."""

from types import SimpleNamespace

from clauselight import layout
from clauselight.chunking import clause
from clauselight.claims import modality, statements


def page(*rows):
    """Lay words out on a page. Each row is (y, [(x, text), ...])."""
    text, lines = "", []
    for y, pieces in rows:
        runs = []
        for x, piece in pieces:
            for w in piece.split():
                runs.append([len(text), len(text) + len(w), x, y, x + 0.01 * len(w), y + 0.012, w])
                text += w + " "
                x += 0.01 * len(w) + 0.006
        lines.append((runs[0][0], runs[-1][1], runs))
        text = text[:-1] + "\n"
    return lines, text


def test_a_table_without_lines_is_found_by_its_columns():
    lines, text = page((.10, [(.1, "Rates for this year")]), (.15, [(.1, "Role"), (.5, "Hours"), (.7, "Rate")]),
                       (.17, [(.1, "Designer"), (.5, "120"), (.7, "$140")]), (.19, [(.1, "Developer"), (.5, "300"), (.7, "$155")]),
                       (.26, [(.1, "Rates are reviewed every year and may rise on sixty days notice to the client.")]))
    found = layout.blocks(lines, text, [])
    assert [b["type"] for b in found].count("table") == 1
    rows = layout.texts(next(b for b in found if b["type"] == "table")["grid"])
    assert rows == [["Role", "Hours", "Rate"], ["Designer", "120", "$140"], ["Developer", "300", "$155"]]
    assert layout.numeric_columns(rows)[-1]


def test_headings_and_paragraphs_are_told_apart():
    lines, text = page((.10, [(.1, "3. Fees")]), (.12, [(.1, "The client pays each invoice within thirty days of receiving it.")]),
                       (.134, [(.1, "Late payments carry interest at one percent.")]), (.18, [(.1, "4. Ending this agreement")]))
    assert [b["type"] for b in layout.blocks(lines, text, [])] == ["heading", "paragraph", "heading"]


def test_a_rough_box_is_tidied_to_the_blocks_it_means():
    found = [{"type": "heading", "box": [.1, .1, .3, .12]}, {"type": "table", "box": [.1, .2, .9, .4]}]
    assert layout.pick(found, [.15, .18, .85, .42]) == found[1:]
    assert layout.pick(found, [.5, .3, .52, .31]) == found[1:]
    assert layout.pick(found, [.5, .6, .6, .7]) == []


def test_statements_come_from_rules_and_values_not_filler():
    text = ("1. Payment\nThe Client must pay each invoice within 30 days. Interest of 1.5% applies if payment is late.\n"
            "2. Notices\nAcme Inc. may not assign this agreement unless the Client agrees in writing.\n")
    passages = [SimpleNamespace(ord=i, start=c.start, end=c.end, path=c.path) for i, c in enumerate(clause(text))]
    got = statements(text, passages, [])
    said = [s["text"] for s in got]
    assert any("30 days" in s for s in said) and any(s.startswith("Acme Inc. may not assign") for s in said)
    ban = next(s for s in got if "assign" in s["text"])
    assert ban["modality"] == "must not" and ban["conditions"].startswith("unless")
    assert all(text[s["start"]:s["end"]].split() == s["text"].split() for s in got)


def test_kind_of_rule():
    assert [modality(x) for x in ("Pets are not allowed.", "The tenant shall insure the unit.", "Either party may leave.", "Rent is $900.")] \
        == ["must not", "must", "may", "is"]
