"""Checks that run on every answer before it is shown."""

from __future__ import annotations

import re

_SAME = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
         "‑": "-"}
_ELLIPSIS = re.compile(r"\s*(?:\[?\.{3,}\]?|…)\s*")


def squeeze(text: str, start: int = 0) -> tuple[str, list[int]]:
    """Text without whitespace, hyphens or case, plus the offset each kept character came from.

    Line wraps and hyphenation differ between a PDF and a model's copy of it. Nothing else may.
    """
    out, at = [], []
    for i, ch in enumerate(text):
        ch = _SAME.get(ch, ch)
        if ch.isspace() or ch == "-":
            continue
        for c in ch.lower():
            out.append(c)
            at.append(start + i)
    return "".join(out), at


def find(quote: str, text: str, start: int, end: int) -> list[tuple[int, int]] | None:
    """Where a quote sits inside text[start:end]. Every part around an ellipsis must be present."""
    hay, at = squeeze(text[start:end], start)
    spans, pos = [], 0
    for part in _ELLIPSIS.split(quote.strip().strip("\"“”")):
        needle, _ = squeeze(part)
        if not needle:
            continue
        i = hay.find(needle, pos)
        if i < 0:
            return None
        spans.append((at[i], at[i + len(needle) - 1] + 1))
        pos = i + len(needle)
    if not spans or sum(b - a for a, b in spans) < 8:
        return None
    return spans


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
          "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
          "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
          "ninety": "90", "hundred": "100"}


def numbers(text: str) -> set[str]:
    low = text.lower()
    found = {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(low)}
    found |= {v for w, v in _WORDS.items() if re.search(rf"\b{w}\b", low)}
    return found


def untraced_numbers(claim: str, sources: str) -> list[str]:
    """Numbers written as digits in a claim that appear nowhere in the passages behind it."""
    have = numbers(sources)
    said = {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(claim)}
    return sorted(said - have)
