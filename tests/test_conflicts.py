"""The rules around the model: what gets compared, and what is needed before a finding is shown."""

import numpy as np

from clauselight import conflicts, structure


class Vec:
    def __init__(self, *v):
        self.v = np.array(v, dtype=np.float32) / np.linalg.norm(v)

    def to_numpy(self):
        return self.v


def claim(i, doc, vec, text="", quantities=(), start=0, **over):
    return {"id": i, "document_id": doc, "embedding": Vec(*vec), "attribute": "payment due period", "topic": "payment", "entity_id": None,
            "modality": "must", "quantities": list(quantities), "start_char": start, "end_char": start + max(1, len(text)), "conditions": "",
            "exceptions": "", "quote": text, "value_text": text, "ord": 0, "page": 1, "statement": text, **over}


def days(n):
    return {"kind": "period", "value": str(n), "unit": "days", "raw": f"{n} days"}


def test_only_statements_on_the_same_matter_are_paired():
    cs = [claim(1, "a", (1, 0, 0)), claim(2, "b", (1, 0.1, 0)), claim(3, "b", (0, 0, 1), attribute="governing law", topic="law")]
    assert [(a["id"], b["id"]) for _, a, b in conflicts.candidates(cs, {"a", "b"}, set())] == [(1, 2)]


def test_new_documents_are_compared_without_repeating_old_pairs():
    cs = [claim(1, "a", (1, 0)), claim(2, "b", (1, 0.1)), claim(3, "c", (1, 0.2))]
    fresh = conflicts.candidates(cs, {"c"}, {(1, 2)})
    assert {(a["id"], b["id"]) for _, a, b in fresh} == {(1, 3), (2, 3)}


def test_equal_values_need_no_model_but_conditions_do():
    a = claim(1, "a", (1, 0), quantities=[days(30)])
    b = claim(2, "b", (1, 0), quantities=[{"kind": "period", "value": "1", "unit": "months", "raw": "one month"}])
    assert conflicts.plainly_equal(a, b)
    assert not conflicts.plainly_equal(a, {**b, "conditions": "for hosting only"})
    assert not conflicts.plainly_equal(a, {**b, "quantities": [days(45)]})


def test_one_dispute_across_documents_is_one_group():
    a, b, c, d = (claim(i, x, (1, 0), "some words", start=i * 100) for i, x in ((1, "a"), (2, "b"), (3, "c"), (4, "d")))
    assert sorted(len(g) for g in conflicts.group([(a, b), (b, c), (d, {**d, "id": 9, "document_id": "e"})])) == [2, 3]


def test_two_claims_from_the_same_words_are_one_source():
    a1, a2 = claim(1, "a", (1, 0), "interest of 1.5% per month", start=10), claim(2, "a", (1, 0), "1.5% per month", start=22)
    b, c = claim(3, "b", (1, 0), "x", start=5), claim(4, "c", (1, 0), "y", start=5)
    assert len(conflicts.group([(a1, b), (a2, c)])) == 1


TEXT = {"a": "Invoices are due within 30 days.", "b": "Invoices are due within 45 days. This order prevails over the agreement."}
DOCS = {k: {"text": v, "title": k} for k, v in TEXT.items()}


def verdict(qa="within 30 days", qb="within 45 days", **over):
    return {"group": 1, "verdict": "confirmed", "category": "numerical discrepancy", "severity": "major", "title": "t", "explanation": "e",
            "agree": "", "differ": "", "scope": "", "settle": "", "controls": "", "basis": "", "sources": [
                {"source": "A", "value": "30 days", "quote": qa, "stance": "conflicting"},
                {"source": "B", "value": "45 days", "quote": qb, "stance": "conflicting"}], **over}


def pair():
    return [claim(1, "a", (1, 0), TEXT["a"]), claim(2, "b", (1, 0), TEXT["b"][:32])]


def test_a_real_difference_is_kept_and_located():
    v = conflicts.settle(verdict(), pair(), DOCS)
    assert v["verdict"] == "confirmed" and v["recomputed"] == "the values differ"
    assert [TEXT[k][s["start"]:s["end"]] for k, s in zip("ab", v["sources"])] == ["within 30 days", "within 45 days"]


def test_code_overrules_the_model_when_values_are_equal():
    docs = {"a": DOCS["a"], "b": {"text": "Invoices are due within one month.", "title": "b"}}
    group = [pair()[0], claim(2, "b", (1, 0), docs["b"]["text"])]
    v = conflicts.settle(verdict(qb="within one month"), group, docs)
    assert v["verdict"] == "rejected" and v["category"] == "agreement"


def test_code_overrules_the_model_whatever_the_category():
    docs = {"a": {"text": "Report a breach within seventy-two (72) hours.", "title": "a"},
            "b": {"text": "Breaches are reported within three days.", "title": "b"}}
    group = [claim(1, "a", (1, 0), docs["a"]["text"]), claim(2, "b", (1, 0), docs["b"]["text"])]
    v = verdict("within seventy-two (72) hours", "within three days", category="direct contradiction")
    assert conflicts.settle(v, group, docs)["category"] == "agreement"

    docs["b"]["text"] = "Late amounts carry interest of 1.5% per month."
    v = verdict("within seventy-two (72) hours", "interest of 1.5% per month", category="direct contradiction")
    assert conflicts.settle(v, group, docs)["recomputed"] == "the sources state different kinds of value"


def test_evidence_is_where_the_quote_is_not_where_the_model_said():
    v = verdict()
    v["sources"][0]["source"], v["sources"][1]["source"] = "B", "A"
    got = conflicts.settle(v, pair(), DOCS)["sources"]
    assert [(s["claim"]["document_id"], TEXT[s["claim"]["document_id"]][s["start"]:s["end"]]) for s in got] \
        == [("a", "within 30 days"), ("b", "within 45 days")]


def test_a_source_with_invented_words_is_left_out():
    v = conflicts.settle(verdict(qb="within 90 days"), pair(), DOCS)
    assert len(v["sources"]) == 1 and v["verdict"] == "rejected"


def test_two_outdated_copies_do_not_hide_the_change():
    """The lease and the broker's summary both say $8,400. The amendment says $10,750."""
    docs = {"a": {"text": "Monthly base rent is $8,400.", "title": "Lease"}, "b": {"text": "Monthly base rent $8,400", "title": "Summary"},
            "c": {"text": "From January 1, 2026, monthly base rent is $10,750.", "title": "Amendment"}}
    group = [claim(i, k, (1, 0), docs[k]["text"]) for i, k in enumerate("abc", 1)]
    v = verdict(category="outdated information")
    v["sources"] = [{"source": "A", "value": "$8,400", "quote": "base rent is $8,400", "stance": "superseded"},
                    {"source": "Summary", "value": "$8,400", "quote": "Monthly base rent $8,400", "stance": "superseded"},
                    {"source": "First Amendment", "value": "$10,750", "quote": "monthly base rent is $10,750", "stance": "supporting"}]
    got = conflicts.settle(v, group, docs)
    assert got["verdict"] == "confirmed" and got["recomputed"] == "the values differ"
    assert [s["claim"]["document_id"] for s in got["sources"]] == ["a", "b", "c"]


def test_one_sided_findings_are_dropped():
    v = verdict()
    v["sources"] = v["sources"][:1]
    assert conflicts.settle(v, pair(), DOCS)["verdict"] == "rejected"


def test_a_document_prevails_only_if_its_words_exist():
    v = conflicts.settle(verdict(controls="B", basis="This order prevails over the agreement"), pair(), DOCS)
    assert v["controls"] == "b" and v["sources"][1]["stance"] == "prevailing"
    v = conflicts.settle(verdict(controls="B", basis="The newest document always wins"), pair(), DOCS)
    assert v["controls"] == "" and v["basis"] == ""


def test_loosely_linked_statements_are_judged_apart():
    """A chain where each link is similar but the ends are not must not become one group."""
    a, b, c = claim(1, "a", (1, 0), start=0), claim(2, "b", (1, 0.6), start=50), claim(3, "c", (1, 1.6), start=90)
    assert sorted(len(g) for g in conflicts.group([(a, b), (b, c)])) == [2, 2]


def doc(i, text, **over):
    return {"id": i, "text": text, "sha256": str(i), "filename": f"{i}.pdf", "title": f"Doc {i}", "kind": "", "profile": {}, **over}


LONG = "The supplier will deliver the goods to the buyer at the address given in the order and will pay for the carriage. " * 4


def test_copies_ignore_formatting_and_versions_show_changes():
    (same,) = structure.copies([doc(1, LONG), doc(2, LONG.replace(" ", "\n").upper())])
    assert same["exact"]
    (version,) = structure.copies([doc(1, LONG + "Payment in 30 days."), doc(2, LONG + "Payment in 60 days.")])
    assert [(c["a"]["text"], c["b"]["text"]) for c in version["changes"]] == [("30", "60")]
    assert structure.copies([doc(1, LONG), doc(2, "An unrelated note about parking near the office on weekdays.")]) == []


def test_missing_attachments():
    body = "x " * 100
    lease = doc(1, f"Parking is described in Exhibit C. Fees are in Schedule 2.\nSchedule 2\nFees and charges\n{body}")
    assert [m["name"] for m in structure.missing_attachments([lease])] == ["Exhibit C"]
    assert structure.missing_attachments([lease, doc(2, body, filename="Exhibit C Parking.pdf")]) == []
    wrapped = doc(3, f"The tools listed in\nExhibit B, which the Supplier keeps and licenses to the Client.\n{body}")
    assert [m["name"] for m in structure.missing_attachments([wrapped])] == ["Exhibit B"]


def test_amendment_without_its_agreement():
    amendment = doc(1, "Amendment", profile={"changes": "Master Services Agreement"})
    assert len(structure.missing_parents([amendment])) == 1
    assert structure.missing_parents([amendment, doc(2, "Master Services Agreement between A and B")]) == []
    party = [{"name": "NETGEAR, Inc."}, {"name": "Ingram Micro"}]
    same = {"profile": {"changes": "Distribution Agreement", "entities": party}}
    assert structure.missing_parents([doc(1, "x", **same), doc(2, "Distributor deal", profile={"entities": party})]) == []


def test_a_file_inside_another_is_not_a_version_of_it():
    (p,) = structure.copies([doc(1, LONG), doc(2, LONG + "Further pages follow here with quite different words about parking, "
                                                        "keys, cleaning, lifts, bins, post, visitors and fire drills. " * 1)])
    assert p["inside"] is None or p["inside"][0]["id"] == 1


def test_neighbouring_rules_are_separate_findings(monkeypatch):
    known = [{"finding_id": 1, "title": "Client data in US only or US and Ireland", "document_id": d, "start_char": a, "end_char": a + 50}
             for d, a in (("a", 1000), ("b", 500))]
    monkeypatch.setattr(conflicts.db, "rows", lambda *_: known)

    def at(a, b):
        return [{"claim": {"document_id": d}, "start": s, "end": s + 40} for d, s in (("a", a), ("b", b))]

    assert not conflicts.repeats(1, at(930, 560), "Breach notice in 72 hours or 5 business days")
    assert conflicts.repeats(1, at(930, 560), "Client data stored in US or also in Ireland")
    assert conflicts.repeats(1, at(1010, 510), "Anything that quotes the same words")
    assert not conflicts.repeats(1, at(1010, 5000), "Client data stored in US or also in Ireland")


def test_a_lower_document_cannot_excuse_a_ban():
    docs = {"a": {"text": "The Supplier may not use subcontractors without consent.", "title": "Agreement", "profile": {}},
            "b": {"text": "Brightwell may engage subcontractors for testing.", "title": "Order", "profile": {}}}
    group = [claim(1, "a", (1, 0), docs["a"]["text"], modality="must not"), claim(2, "b", (1, 0), docs["b"]["text"], modality="may")]

    def judged():
        return conflicts.settle(verdict("may not use subcontractors", "may engage subcontractors", verdict="rejected",
                                        category="valid exception"), group, docs)

    got = judged()
    assert (got["verdict"], got["category"]) == ("uncertain", "potential contradiction")
    docs["b"]["profile"]["changes"] = "Agreement"
    assert judged()["verdict"] == "rejected"
