import pytest

from clauselight.values import calculate, check_sums, read, relation, word_number


def one(text):
    (q,) = read(text)
    return q.kind, q.value, q.unit


@pytest.mark.parametrize("text, want", [
    ("thirty (30) days", ("period", "30", "days")),
    ("ninety days", ("period", "90", "days")),
    ("ten (10) business days", ("period", "10", "business days")),
    ("two years", ("period", "24", "months")),
    ("a five-year term", ("period", "60", "months")),
    ("net 45", ("period", "45", "days")),
    ("$1.2 million", ("money", "1200000", "USD")),
    ("$18,400.00", ("money", "18400", "USD")),
    ("EUR 5,000", ("money", "5000", "EUR")),
    ("£2k", ("money", "2000", "GBP")),
    ("1.5% ", ("percent", "1.5", "%")),
    ("five percent (5%)", ("percent", "5", "%")),
    ("March 3, 2026", ("date", "2026-03-03", "")),
    ("the 17th day of May, 2017", ("date", "2017-05-17", "")),
    ("2026-01-31", ("date", "2026-01-31", "")),
    ("12 feet", ("measure", "3.6576", "length")),
])
def test_reads(text, want):
    got = read(text)
    assert (got[0].kind, got[0].value, got[0].unit) == want


def test_ambiguous_dates_are_not_guessed():
    assert not [q for q in read("due 4/5/2026") if q.kind == "date"]
    assert read("due 4/25/2026")[0].value == "2026-04-25"


@pytest.mark.parametrize("a, b, want", [
    ("within 30 days", "within thirty (30) days", "equal"),
    ("within 30 days", "net 45", "differ"),
    ("one month", "30 days", "equal"),
    ("twelve months", "one year", "equal"),
    ("10 days", "10 business days", "incomparable"),
    ("$5,000", "EUR 5,000", "incomparable"),
    ("$5,000", "$5.0 thousand", "equal"),
    ("1 foot", "30.48 cm", "equal"),
    ("5%", "$5", "incomparable"),
    ("48 hours", "2 days", "equal"),
])
def test_compares(a, b, want):
    assert relation(read(a), read(b)) == want


def test_word_numbers():
    assert word_number("one hundred and twenty") == 120
    assert word_number("forty-five") == 45
    assert word_number("several") is None


def test_column_sums():
    rows = [["Item", "Fee"], ["Design", "$12,000"], ["Build", "$48,500"], ["Total", "$62,500"]]
    (p,) = check_sums(rows)
    assert (p["stated"], p["added"], p["col"]) == ("62500", "60500", 1)
    rows[-1][1] = "$60,500"
    assert check_sums(rows) == []
    assert check_sums([["A", "B"], ["x", "$1"], ["Total", "$5"]]) == []


def test_calculations_are_arithmetic_only():
    assert calculate("a * b / 100", {"a": "18400", "b": "1.5"}) == "276"
    assert calculate("a + missing", {"a": "1"}) is None
    assert calculate("__import__('os')", {}) is None
    assert calculate("a / b", {"a": "1", "b": "0"}) is None


def test_spreadsheet_keeps_numbers_and_disarms_formulas():
    import io

    from openpyxl import load_workbook

    from clauselight.probe import markdown, spreadsheet
    rows = [["Item", "Fee"], ["=cmd()", "$1,200.50"], ["", "n/a"]]
    cells = [[c.value for c in r] for r in load_workbook(io.BytesIO(spreadsheet(rows))).active.rows]
    assert cells == [["Item", "Fee"], ["'=cmd()", 1200.5], [None, "n/a"]]
    assert markdown([["a|b"], ["c"]]).splitlines()[0] == "| a\\|b |"
