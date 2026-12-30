import pytest

from oddclause import llm

from .model_server import ModelServer

SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"],
          "additionalProperties": False}


@pytest.fixture
def use(monkeypatch):
    spent = []
    monkeypatch.setenv("TEST_KEY", "secret")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm.runs, "over_budget", lambda: False)
    monkeypatch.setattr(llm.runs, "spent", spent.append)

    def chain(*providers):
        names = [f"p{i}" for i in range(len(providers))]
        cfg = {"roles": {"answer": names}, "providers": {
            n: {"model": "test-model", "api_key_env": "TEST_KEY", **p} for n, p in zip(names, providers)}}
        monkeypatch.setattr(llm, "config", lambda: cfg)
        return spent
    return chain


@pytest.mark.parametrize("kind", ["anthropic", "openai"])
def test_schema_is_enforced_and_tokens_are_counted(use, kind):
    with ModelServer({"reply": "30 days"}) as api:
        spent = use({"type": kind, "base_url": api.url, "enforces_schema": True, "label": "Test"})
        r = llm.ask("answer", "Rules", "How long?", SCHEMA)
    body = api.requests[0][2]
    assert r.data == {"reply": "30 days"} and r.model == "Test" and spent == [120]
    sent = body["output_config"]["format"] if kind == "anthropic" else body["response_format"]["json_schema"]
    assert sent["schema"]["properties"]["reply"] == {"type": "string"}
    assert body["messages"][-1]["content"] == "How long?"


def test_next_provider_answers_when_the_first_fails(use):
    with ModelServer("x", status=529) as down, ModelServer({"reply": "ok"}) as up:
        use({"type": "anthropic", "base_url": down.url}, {"type": "openai", "base_url": up.url, "label": "Backup"})
        r = llm.ask("answer", "", "q", SCHEMA)
    assert r.model == "Backup" and len(down.requests) == 2 and len(up.requests) == 1


def test_declined_reply_is_an_error_but_still_counts(use):
    with ModelServer({"reply": ""}, stop="refusal") as api:
        spent = use({"type": "anthropic", "base_url": api.url})
        with pytest.raises(llm.LLMError, match="refusal"):
            llm.ask("answer", "", "q", SCHEMA)
    assert spent == [120, 120]


def test_error_does_not_repeat_the_document(use):
    with ModelServer("x", status=400) as api:
        use({"type": "anthropic", "base_url": api.url})
        with pytest.raises(llm.LLMError) as e:
            llm.ask("answer", "", "the secret clause", SCHEMA)
    assert str(e.value) == "provider returned 400"
