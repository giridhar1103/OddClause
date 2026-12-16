"""Amounts, dates, periods and measures, read and compared by code.

A language model decides whether two statements are about the same thing. Whether 30 days equals one
month, or whether a column adds up, is settled here.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split()
TENS = {w: 10 * (i + 2) for i, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split())}
MONTHS = {m: i + 1 for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split())}
SCALE = {"hundred": 100, "thousand": 1000, "k": 1000, "million": 10 ** 6, "m": 10 ** 6,
         "mm": 10 ** 6, "billion": 10 ** 9, "bn": 10 ** 9}
CURRENCY = {"$": "USD", "us$": "USD", "usd": "USD", "dollars": "USD", "dollar": "USD", "€": "EUR",
            "eur": "EUR", "euros": "EUR", "£": "GBP", "gbp": "GBP", "pounds sterling": "GBP",
            "cad": "CAD", "c$": "CAD", "aud": "AUD", "a$": "AUD", "chf": "CHF", "₹": "INR",
            "inr": "INR", "¥": "JPY", "jpy": "JPY"}

# unit -> (dimension, factor to the base unit)
MEASURES = {
    "mm": ("length", "0.001"), "cm": ("length", "0.01"), "m": ("length", "1"),
    "meter": ("length", "1"), "metre": ("length", "1"), "km": ("length", "1000"),
    "inch": ("length", "0.0254"), "foot": ("length", "0.3048"), "feet": ("length", "0.3048"),
    "ft": ("length", "0.3048"), "yard": ("length", "0.9144"), "mile": ("length", "1609.344"),
    "kg": ("mass", "1"), "kilogram": ("mass", "1"), "g": ("mass", "0.001"),
    "lb": ("mass", "0.45359237"), "pound": ("mass", "0.45359237"), "tonne": ("mass", "1000"),
    "sq ft": ("area", "0.09290304"), "square feet": ("area", "0.09290304"),
    "square foot": ("area", "0.09290304"), "sqm": ("area", "1"), "square metre": ("area", "1"),
    "square meter": ("area", "1"), "gb": ("data", "1"), "tb": ("data", "1000"),
    "mb": ("data", "0.001"),
}
PERIOD = {"hour": ("hours", 1), "day": ("days", 1), "week": ("days", 7), "month": ("months", 1),
          "quarter": ("months", 3), "year": ("months", 12)}


@dataclass(frozen=True)
class Quantity:
    kind: str          # money, percent, period, date, measure, number
    value: str         # exact decimal in the base unit, or an ISO date
    unit: str          # USD, %, days, business days, months, hours, length, or ""
    raw: str           # as written

    def to_json(self) -> dict:
        return asdict(self)


def word_number(text: str) -> int | None:
    """'forty-five' -> 45, 'one hundred and twenty' -> 120."""
    total = current = 0
    seen = False
    for w in re.findall(r"[a-z]+", text.lower()):
        if w == "and":
            continue
        if w in UNITS:
            current += UNITS.index(w)
        elif w in TENS:
            current += TENS[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        elif w in ("thousand", "million"):
            total += max(current, 1) * SCALE[w]
            current = 0
        else:
            return None
        seen = True
    return total + current if seen else None


_NUMWORD = "|".join([*UNITS[1:], *TENS, "hundred", "thousand", "million"])
_WORDS = rf"(?:(?:{_NUMWORD})(?:[\s-]+(?:and\s+)?(?:{_NUMWORD}))*)"
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_SCALE = r"(?:\s*(?:hundred|thousand|million|billion|bn|mm|k|m)\b)?"
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_PATTERNS = [
    ("date", re.compile(rf"\b(?P<mon>{_MON})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})"
                        rf"|\b(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:day\s+of\s+)?(?P<mon2>{_MON}),?"
                        rf"\s+(?P<y2>\d{{4}})|\b(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})\b"
                        r"|\b(?P<us>\d{1,2}/\d{1,2}/\d{4})\b", re.I)),
    ("money", re.compile(rf"(?P<sym>us\$|c\$|a\$|[$€£₹¥]|\b(?:usd|eur|gbp|cad|aud|chf|inr|jpy))\s*"
                         rf"(?P<n>{_NUM})(?P<s>{_SCALE})"
                         rf"|(?P<n2>{_NUM})(?P<s2>{_SCALE})\s*(?P<sym2>usd|eur|gbp|cad|aud|chf|inr|"
                         r"jpy|dollars?|euros|pounds sterling)\b", re.I)),
    ("percent", re.compile(rf"(?:(?P<w>{_WORDS})\s*\(\s*)?(?P<n>{_NUM})\s*%?\s*\)?\s*"
                           rf"(?:%|percent|per\s?cent)|(?P<w2>{_WORDS})\s+per\s?cent", re.I)),
    ("period", re.compile(rf"(?:(?P<w>{_WORDS})\s*)?(?:\(\s*(?P<p>\d+)\s*\)|(?P<n>{_NUM}))?[\s-]*"
                          r"(?P<biz>(?:business|working)[\s-]+)?(?P<cal>calendar[\s-]+)?"
                          r"(?P<u>hour|day|week|month|quarter|year)s?\b", re.I)),
    ("net", re.compile(r"\bnet[\s-]+(?P<n>\d{1,3})\b(?!\s*(?:%|days?))", re.I)),
    ("measure", re.compile(rf"(?P<n>{_NUM})\s*(?P<u>{'|'.join(sorted(MEASURES, key=len)[::-1])})"
                           r"(?:e?s)?\b")),
    ("number", re.compile(rf"(?<![\w.$])(?P<n>{_NUM})(?![\w%])")),
]


def _dec(text: str, scale: str = "") -> Decimal:
    return Decimal(text.replace(",", "")) * SCALE.get(scale.strip().lower(), 1)


def _plain(d: Decimal) -> str:
    return format(d.normalize(), "f")


def _read(kind: str, m: re.Match) -> Quantity | None:
    g, raw = m.groupdict(), m.group().strip()
    if kind == "date":
        try:
            if g["iso"]:
                d = date.fromisoformat(g["iso"])
            elif g["us"]:
                mo, da, y = map(int, g["us"].split("/"))
                # 4/5/2026 is April 5 in one country and 4 May in another, so it is left out.
                if mo <= 12 and da <= 12 and mo != da:
                    return None
                d = date(y, mo, da) if mo <= 12 else date(y, da, mo)
            else:
                mon = MONTHS[(g["mon"] or g["mon2"])[:3].lower()]
                d = date(int(g["y"] or g["y2"]), mon, int(g["d"] or g["d2"]))
        except ValueError:
            return None
        return Quantity("date", d.isoformat(), "", raw)
    if kind == "money":
        cur = CURRENCY[(g["sym"] or g["sym2"]).lower()]
        return Quantity("money", _plain(_dec(g["n"] or g["n2"], g["s"] or g["s2"] or "")), cur, raw)
    if kind == "percent":
        n = _dec(g["n"]) if g["n"] else Decimal(word_number(g["w2"]) or 0)
        return Quantity("percent", _plain(n), "%", raw)
    if kind == "net":
        return Quantity("period", g["n"], "days", raw)
    if kind == "period":
        n = g["p"] or g["n"] or (word_number(g["w"]) if g["w"] else None)
        if n is None:
            return None
        unit, factor = PERIOD[g["u"].lower()]
        return Quantity("period", _plain(_dec(str(n)) * factor),
                        "business days" if g["biz"] else unit, raw)
    if kind == "measure":
        unit, factor = MEASURES[g["u"]]
        return Quantity("measure", _plain(_dec(g["n"]) * Decimal(factor)), unit, raw)
    return Quantity("number", _plain(_dec(g["n"])), "", raw)


def read(text: str) -> list[Quantity]:
    """Every quantity in a piece of text, in order, without counting any characters twice."""
    text = " ".join(text.split())
    taken: list[tuple[int, int]] = []
    found = []
    for kind, pattern in _PATTERNS:
        for m in pattern.finditer(text):
            if any(m.start() < b and m.end() > a for a, b in taken):
                continue
            try:
                q = _read(kind, m)
            except InvalidOperation:
                q = None
            if q:
                taken.append(m.span())
                found.append((m.start(), q))
    return [q for _, q in sorted(found, key=lambda f: f[0])]


def same(a: Quantity, b: Quantity) -> bool | None:
    """True or False when two quantities can be compared, None when they can't.

    Different currencies can't: an exchange rate is evidence this code doesn't have. Months and
    days compare as equal within the length a month can have.
    """
    if a.kind != b.kind:
        return None
    if a.kind == "date":
        return a.value == b.value
    x, y = Decimal(a.value), Decimal(b.value)
    if a.unit == b.unit:
        return abs(x - y) <= Decimal("0.005") * max(abs(x), abs(y)) if a.kind == "measure" \
            else x == y
    if a.kind != "period":
        return None
    units = {a.unit, b.unit}
    if units == {"days", "months"}:
        days, months = (x, y) if a.unit == "days" else (y, x)
        return 28 * months <= days <= 31 * months
    if units == {"hours", "days"}:
        hours, days = (x, y) if a.unit == "hours" else (y, x)
        return hours == 24 * days
    return None


def relation(a: list[Quantity], b: list[Quantity]) -> str:
    """How two statements' quantities compare: equal, differ, or incomparable."""
    verdicts = []
    for q in a:
        fits = [v for r in b if (v := same(q, r)) is not None]
        if fits:
            verdicts.append(any(fits))
    if not verdicts:
        return "incomparable"
    return "equal" if all(verdicts) else "differ"


def check_sums(rows: list[list[str]]) -> list[dict]:
    """Columns of a table whose total row doesn't match the rows above it."""
    problems = []
    if len(rows) < 3:
        return problems
    total = next((i for i in range(len(rows) - 1, 1, -1)
                  if re.match(r"\s*(grand\s+)?total\b", " ".join(rows[i][:2]), re.I)), None)
    if total is None:
        return problems
    first = next((i + 1 for i in range(total - 1, 0, -1)
                  if re.match(r"\s*(sub)?total\b", rows[i][0] or "", re.I)), 1)
    for c in range(1, len(rows[0])):
        want = [q for q in read(rows[total][c] or "") if q.kind in ("money", "number")]
        parts = [(i, [q for q in read(rows[i][c] or "") if q.kind in ("money", "number")])
                 for i in range(first, total)]
        if len(want) != 1 or any(len(p) != 1 for _, p in parts) or len(parts) < 2:
            continue
        if any(p[0].unit != want[0].unit for _, p in parts):
            continue
        added = sum(Decimal(p[0].value) for _, p in parts)
        if added != Decimal(want[0].value):
            problems.append({"col": c, "total_row": total, "rows": [i for i, _ in parts],
                             "stated": want[0].value, "added": _plain(added),
                             "unit": want[0].unit, "inputs": [p[0].raw for _, p in parts]})
    return problems


_ALLOWED = re.compile(r"[\d.+\-*/() ]+")


def calculate(formula: str, inputs: dict[str, str]) -> str | None:
    """Evaluate simple arithmetic over named inputs, such as "a * b / 100"."""
    text = re.sub(r"[a-z]\w*", lambda m: f"({inputs.get(m.group(), '?')})", formula)
    if not _ALLOWED.fullmatch(text) or "**" in text or len(text) > 300:
        return None
    import ast
    import operator as op
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv}

    def run(n):
        if isinstance(n, ast.Constant):
            return Decimal(str(n.value))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -run(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](run(n.left), run(n.right))
        raise ValueError

    try:
        return _plain(round(run(ast.parse(text, mode="eval").body), 4))
    except (ValueError, SyntaxError, ArithmeticError):
        return None
