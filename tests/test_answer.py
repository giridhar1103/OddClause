"""The answer flow with a scripted model, so every branch is covered without calling one."""

import pytest

from clauselight import answer, llm
from clauselight.search import Passage

TEXT = ("1. Term. This agreement lasts two years. "
        "2. Notice. Either party may end it on 60 days notice. "
        "3. Law. New York law governs.")


def passage(n, a, b):
    return Passage(n, n, [f"{n + 1}"], TEXT.index(a), TEXT.index(b) + len(b), 1, "")


PASSAGES = [passage(0, "1. Term", "two years."), passage(1, "2. Notice", "60 days notice."),
            passage(2, "3. Law", "governs.")]


@pytest.fixture
def ask(monkeypatch):
    def run(replies, found=(0, 1)):
        seen = {"prompts": [], "searches": []}
        monkeypatch.setattr(answer, "load", lambda _: PASSAGES)
        monkeypatch.setattr(answer, "attach_pages", lambda *_: None)

        def search(_, passages, queries, k=10):
            seen["searches"].append(queries)
            return [passages[i] for i in (found if len(seen["searches"]) == 1 else (2,))]

        def model(role, system, prompt, schema):
            seen["prompts"].append(prompt)
            return llm.Reply(replies[min(len(seen["prompts"]), len(replies)) - 1], "test", 1)

        monkeypatch.setattr(answer, "search", search)
        monkeypatch.setattr(answer.llm, "ask", model)
        out = answer.Answerer({"id": 1, "title": "T", "text": TEXT}).run("How do I leave?")
        return out, seen

    return run


def reply(status, points=(), searches=()):
    return {"status": status, "searches": list(searches), "points": [
        {"text": t, "quotes": [{"passage": p, "quote": q} for p, q in qs]} for t, qs in points]}


GOOD = ("Either side can leave on 60 days' notice.", [(1, "end it on 60 days notice")])


def test_good_answer_takes_one_call(ask):
    out, seen = ask([reply("answered", [GOOD])])
    assert out["status"] == "answered" and len(seen["prompts"]) == 1
    q = out["points"][0]["quotes"][0]
    assert TEXT[q["start"]:q["end"]] == "end it on 60 days notice"


def test_invented_quote_is_redone(ask):
    bad = ("You can leave today.", [(1, "may end it at any time")])
    out, seen = ask([reply("answered", [bad]), reply("answered", [GOOD])])
    assert "is not in passage 1" in seen["prompts"][1]
    assert out["removed"] == 0 and out["points"][0]["text"] == GOOD[0]


def test_invented_quote_is_removed_if_it_comes_back(ask):
    bad = ("You can leave today.", [(1, "may end it at any time")])
    out, _ = ask([reply("answered", [GOOD, bad])])
    assert [p["text"] for p in out["points"]] == [GOOD[0]] and out["removed"] == 1
    out, _ = ask([reply("answered", [bad])])
    assert out["status"] == "unverified" and out["points"] == []


def test_wrong_number_is_caught(ask):
    bad = ("Either side can leave on 45 days' notice.", GOOD[1])
    out, seen = ask([reply("answered", [bad]), reply("answered", [GOOD])])
    assert "45 does not appear" in seen["prompts"][1]


def test_missing_clause_gets_a_second_search(ask):
    absent = reply("not_in_contract", [("It doesn't cover insurance.", [])], ["insurance cover"])
    out, seen = ask([absent])
    assert seen["searches"] == [["How do I leave?"], ["insurance cover"]]
    assert out["status"] == "not_in_contract" and out["points"]


def test_quote_credited_to_the_wrong_passage_is_corrected(ask):
    out, _ = ask([reply("answered", [(GOOD[0], [(0, "end it on 60 days notice")])])])
    assert out["points"][0]["quotes"][0]["passage"] == 1


@pytest.mark.parametrize("raw, shown", [
    ("The passages show no automatic renewal.", "The contract shows no automatic renewal."),
    ("Here the passages don't say.", "Here the contract doesn't say."),
    ("The other exits in these passages need a cause.",
     "The other exits in the contract need a cause."),
    ("Safe passage shows care.", "Safe passage shows care."),
])
def test_reader_never_hears_about_passages(raw, shown):
    assert answer.for_reader(raw) == shown
