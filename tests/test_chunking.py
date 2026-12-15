import pytest

from clauselight.chunking import STRATEGIES, clause, contextual, headings

INLINE = ("This Agreement is made between A and B. ARTICLE 5 -- COMPENSATION "
          "5.1 Payment for Services. "
          "EHN will pay Dr. Murray $8,333 per month at the end of each month. " * 3
          + "5.2 Options. Upon execution of this Agreement EHS will grant options to buy shares. ")
LAID_OUT = """CONSULTING AGREEMENT
This agreement is made between Acme and Bob on the first day of May.

ARTICLE 3
CONFIDENTIALITY AND NON-COMPETITION
3.1 Maintenance of Confidential Information. The Consultant shall keep information secret as set
out in Section 4.2 of this Agreement and shall return it when asked to do so by the Company.

ARTICLE 4 TERMINATION
4.1 Notice. Either party may end this agreement on 60 days written notice to the other party.
"""


@pytest.mark.parametrize("name", STRATEGIES)
@pytest.mark.parametrize("text", [INLINE, LAID_OUT, "Short.", "word " * 3000, "x" * 5000])
def test_spans_are_ordered_and_lose_nothing(name, text):
    chunks = STRATEGIES[name](text)
    at = 0
    for c in chunks:
        assert c.start >= at and c.end > c.start
        assert not text[at:c.start].strip(), "text was skipped between passages"
        at = c.end
    assert not text[at:].strip()


def test_heading_on_two_lines_is_one_heading():
    labels = [h[2] for h in headings(LAID_OUT)]
    assert "ARTICLE 3 Confidentiality And Non-Competition" in labels
    assert "ARTICLE 4 TERMINATION" in labels


def test_cross_reference_is_not_a_heading():
    assert not any(h[2].startswith("Section 4.2") for h in headings(LAID_OUT))


def test_clause_numbers_in_running_text_are_found():
    labels = [h[2] for h in headings(INLINE)]
    assert "5.2 Options" in labels


def test_clauses_stay_within_the_limit_and_carry_their_path():
    chunks = clause(LAID_OUT * 20)
    assert max(c.end - c.start for c in chunks) <= 1200
    secret = next(c for c in chunks if "keep information secret" in (LAID_OUT * 20)[c.start:c.end])
    assert "Confidentiality" in " ".join(secret.path)
    assert contextual(LAID_OUT * 20, secret, "Title").startswith("Title > ARTICLE 3")
