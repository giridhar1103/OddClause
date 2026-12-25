"""The rules around the model: what gets compared, and what is needed before a finding is shown."""

import numpy as np

from oddclause import conflicts, structure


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


def test_equal_values_need_no_model_but_conditions_do():
    a = claim(1, "a", (1, 0), quantities=[days(30)])
    b = claim(2, "b", (1, 0), quantities=[{"kind": "period", "value": "1", "unit": "months", "raw": "one month"}])
    keep = conflicts.without_agreements
    assert keep([[a, b]]) == []
    assert keep([[a, {**b, "conditions": "for hosting only"}]]) and keep([[a, {**b, "quantities": [days(45)]}]])
    assert keep([[a, {**b, "modality": "may"}]])


def test_groups_about_one_matter_are_joined_but_chains_are_not():
    a, b, c, d = (claim(i, x, (1, 0)) for i, x in ((1, "a"), (2, "b"), (3, "c"), (4, "d")))
    assert [len(g) for g in conflicts.join([[a, b], [a, b, c]])] == [3]
    assert sorted(len(g) for g in conflicts.join([[a, b], [b, c], [c, d]])) == [2, 2, 2]


def test_a_large_set_is_split_by_subject_and_loses_nothing(monkeypatch):
    monkeypatch.setattr(conflicts, "SHEET", 10)
    cs = [claim(i, "ab"[i % 2], (1, 0.01 * i) if i < 9 else (0.01 * i, 1)) for i in range(18)]
    sheets = conflicts.sheets(cs, {"a", "b"})
    assert {c["id"] for s in sheets for c in s} == set(range(18))
    assert all(len({c["id"] < 9 for c in s}) == 1 for s in sheets)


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


def test_parallel_clauses_for_two_parties_are_two_findings(monkeypatch):
    """In a short order form every sentence is next to every other. Notice to one party is not notice to the other."""
    known = [{"finding_id": 1, "title": "Notice to Boyd: Westlake street address or email", "document_id": d, "start_char": a, "end_char": a + 90}
             for d, a in (("contract", 2000), ("order", 300))]
    monkeypatch.setattr(conflicts.db, "rows", lambda *_: known)
    new = [{"claim": {"document_id": d}, "start": s, "end": s + 90} for d, s in (("contract", 2100), ("order", 400))]
    assert not conflicts.repeats(1, new, "Notice to Cano: street address or email")
    assert conflicts.repeats(1, [{**x, "start": x["start"] - 100, "end": x["end"] - 100} for x in new], "Anything quoting the same words")


def test_a_lower_document_cannot_excuse_a_ban():
    docs = {"a": {"text": "The Supplier may not use subcontractors without consent.", "title": "Agreement", "profile": {}},
            "b": {"text": "Brightwell may engage subcontractors for testing.", "title": "Order", "profile": {}}}
    group = [claim(1, "a", (1, 0), docs["a"]["text"], modality="must not"), claim(2, "b", (1, 0), docs["b"]["text"], modality="may")]

    def judged():
        return conflicts.settle(verdict("may not use subcontractors", "may engage subcontractors", verdict="rejected",
                                        category="valid exception"), group, docs)

    got = judged()
    assert (got["verdict"], got["category"]) == ("uncertain", "potential contradiction")
    bare = conflicts.settle(verdict(verdict="rejected", category="agreement", title="", sources=[]), group, docs)
    assert bare["verdict"] == "uncertain" and {s["side"] for s in bare["sources"]} == {"Allowed", "Not allowed"}
    docs["b"]["profile"]["changes"] = "Agreement"
    assert judged()["verdict"] == "rejected"


def test_twin_clauses_that_differ_in_a_number_are_found_by_code():
    """The rule itself, which is switched off in the pipeline by default."""
    def c(i, text, doc="a"):
        return claim(i, doc, (1, 0), text, start=i * 100)
    cs = [c(1, "Either Party may terminate this Agreement by giving written notice at least six (6) months prior to the end of the term."),
          c(2, "Either Party may terminate this Agreement by giving written notice at least three (3) months prior to the end of the term."),
          c(3, "Notice to Cano shall be sufficient if made or addressed to 801 Cherry Street, Fort Worth."),
          c(4, "Notice to Boyd shall be sufficient if made or addressed to 2003 Navasota Cove, Westlake."),
          c(6, "ISA hereby represents and warrants to Rubicon that it has full power to sign this Agreement."),
          c(7, "Rubicon hereby represents and warrants to ISA that it has full power to sign this Agreement."),
          c(8, "9.1.2 It has the right to perform its obligations under this Agreement in full."),
          c(9, "9.2.2 It has the right to perform its obligations under this Agreement in full."),
          c(5, "Either Party may terminate this Agreement by giving written notice at least six (6) months prior to the end of the term.", "b")]
    assert conflicts.twins(cs, {"a", "b"}) == [(0, 1)]


def test_suggested_questions_are_cleaned():
    from oddclause.conflicts import clean_ask
    assert clean_ask('  "When must Harbor Lane pay invoice 1043"  ') == "When must Harbor Lane pay invoice 1043?"
    assert clean_ask("Who owns\nthe website code?") == "Who owns the website code?"
    assert clean_ask("Why?") == ""
    assert clean_ask("x" * 200) == ""
