"""Provider contracts use MockTransport: no real keys or paid network calls."""
import asyncio
import json

import httpx
import pytest
from starlette.testclient import TestClient

from app import llm
from app.commerce import Profile
from app.main import create_app
from evaluate import evaluate, provider_metrics


def response(arguments, name="interpret_food_request"):
    return {"choices": [{"message": {"tool_calls": [{"function": {"name": name, "arguments": json.dumps(arguments)}}]}}],
            "usage": {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100}}


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_API_KEY", "test-only-secret")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    original = httpx.AsyncClient
    captured = []
    replies = []

    def handler(request):
        captured.append(json.loads(request.content))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        code, body = reply
        return httpx.Response(code, json=body)

    def client(*args, **kwargs):
        if "transport" not in kwargs:
            kwargs["transport"] = httpx.MockTransport(handler)
        return original(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    return captured, replies


def test_valid_function_call_uses_context_without_address_or_coordinates(provider):
    captured, replies = provider
    replies.append((200, response({"query": "dosa", "max_total": 300, "excluded": ["peanut"]})))
    profile = Profile(city="Bengaluru", address="PRIVATE ADDRESS", lat=12.9, lng=77.5)
    events = []
    extracted = asyncio.run(llm.extract("dosa under 300", profile, {"max_eta": 30, "confirmation_id": "PRIVATE CONFIRMATION"}, events))
    assert extracted.query == "dosa" and events[-1]["success"]
    payload = captured[0]
    assert payload["tool_choice"]["function"]["name"] == "interpret_food_request"
    assert [t["function"]["name"] for t in payload["tools"]] == ["interpret_food_request"]
    assert "PRIVATE ADDRESS" not in json.dumps(payload) and "PRIVATE CONFIRMATION" not in json.dumps(payload)
    assert json.loads(payload["messages"][1]["content"])["active_constraints"] == {"max_eta": 30}
    assert events[-1]["usage"]["prompt_tokens"] == 80


@pytest.mark.parametrize("bad", [
    {"quantity": True}, {"quantity": 100}, {"excluded": ["sesame"]}, {"max_eta": -1},
    {"place_order": True}, {"min_spice": 5, "max_spice": 1},
])
def test_bad_preferences_fall_back_without_accepting_partial_data(provider, bad):
    _, replies = provider
    replies.append((200, response(bad)))
    events = []
    assert asyncio.run(llm.extract("food", Profile(city="Bengaluru"), {}, events)) is None
    assert events[-1]["reason"] == "invalid_tool_response"
    assert events[-1]["usage"]["completion_tokens"] == 20
    assert "test-only-secret" not in json.dumps(events)


@pytest.mark.parametrize("code", [401, 429, 500])
def test_http_failure_is_sanitized(provider, code):
    _, replies = provider
    replies.append((code, {"error": "do not expose provider response or test-only-secret"}))
    events = []
    assert asyncio.run(llm.extract("dosa", Profile(city="Bengaluru"), {}, events)) is None
    assert events[-1]["reason"] == f"http_{code}" and events[-1]["attempted"]
    assert "test-only-secret" not in json.dumps(events)


def test_wrong_tool_is_not_executed(provider):
    _, replies = provider
    replies.append((200, response({"confirmation_id": "invented"}, name="place_order")))
    events = []
    assert asyncio.run(llm.extract("yes", Profile(city="Bengaluru"), {}, events)) is None
    assert not events[-1]["success"]


def test_missing_key_makes_no_request_and_llm_eval_refuses(provider, monkeypatch):
    captured, _ = provider
    monkeypatch.delenv("LLM_API_KEY")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    events = []
    assert asyncio.run(llm.extract("dosa", Profile(city="Bengaluru"), {}, events)) is None
    assert not captured and events[-1]["reason"] == "missing_api_key" and not events[-1]["attempted"]
    with pytest.raises(ValueError, match="requires a local"):
        evaluate(True)


def test_insecure_endpoint_does_not_transmit_key(provider, monkeypatch):
    captured, _ = provider
    monkeypatch.setenv("LLM_BASE_URL", "http://example.test")
    events = []
    assert asyncio.run(llm.extract("dosa", Profile(city="Bengaluru"), {}, events)) is None
    assert not captured and events[-1]["reason"] == "invalid_endpoint"


def test_provider_usage_counts_billed_invalid_responses():
    metrics = provider_metrics([
        {"type": "model", "success": False, "attempted": True, "usage": {"prompt_tokens": 80, "completion_tokens": 20}},
        {"type": "model", "success": True, "attempted": True, "usage": {"prompt_tokens": 30, "completion_tokens": 10}},
    ])
    assert metrics["input_tokens"] == 110 and metrics["output_tokens"] == 30
    assert metrics["model_attempts"] == 2 and metrics["model_successes"] == 1 and metrics["fallbacks"] == 1
    assert metrics["usage_complete"]
    assert not provider_metrics([{"type": "model", "attempted": True, "success": False}])["usage_complete"]


def test_full_chat_preserves_grammar_constraints_and_updates_inherited_context(provider, tmp_path):
    _, replies = provider
    with TestClient(create_app(tmp_path / "llm.db")) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        replies.append((200, response({"query": "dosa", "max_total": 9999, "max_eta": 200})))
        first = client.post("/api/chat", headers=headers, json={"message": "dosa under 300 within 30 minutes without peanuts"}).json()
        assert first["action"] == "preview" and first["cart"]["total"] <= 300
        assert first["interpreter"]["mode"] == "llm"
        replies.append((200, response({"max_total": 450})))
        second = client.post("/api/chat", headers=headers, json={"message": "cap my spend at four hundred and fifty"}).json()
        commerce = client.app.state.commerce
        state = commerce.chat_state(commerce.auth(token))
        assert second["action"] == "preview" and second["cart"] == first["cart"]
        assert state["max_total"] == 450 and state["max_eta"] == 30 and state["excluded"] == ["peanut"]
        # Confirmation bypasses the model entirely and still needs the stored preview.
        assert client.post("/api/chat", headers=headers, json={"message": "yes"}).json()["action"] == "placed"


def test_model_outage_uses_parser_and_reports_fallback(provider, tmp_path):
    _, replies = provider
    replies.append((429, {"error": "rate limit"}))
    with TestClient(create_app(tmp_path / "fallback.db")) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        result = client.post("/api/chat", headers=headers, json={"message": "dosa under 300"}).json()
        assert result["action"] == "preview" and result["cart"]["total"] <= 300
        assert result["interpreter"]["mode"] == "fallback" and result["interpreter"]["reason"] == "http_429"
        info = client.get("/api/agent/status", headers=headers).json()
        assert info["configured"] and "key" not in json.dumps(info)


def test_model_unsupported_restriction_does_not_add_food(provider, tmp_path):
    _, replies = provider
    replies.append((200, response({"query": "dosa", "unsupported_restrictions": ["sesame"], "needs_clarification": True})))
    with TestClient(create_app(tmp_path / "unsupported.db")) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        result = client.post("/api/chat", headers={"Authorization": "Bearer " + token}, json={"message": "sesame-free dosa"}).json()
        assert result["action"] == "clarify" and not result["cart"]["items"]


def test_null_optional_flags_are_normalized_without_dropping_validation(provider):
    _, replies = provider
    replies.append((200, response({"query": "dosa", "excluded": None, "needs_clarification": None, "unsupported_restrictions": None})))
    events = []
    extracted = asyncio.run(llm.extract("dosa", Profile(city="Bengaluru"), {}, events))
    assert extracted.excluded == [] and extracted.needs_clarification is False
    assert extracted.unsupported_restrictions == [] and events[-1]["success"]


def test_inferred_category_does_not_narrow_an_explicit_dish(provider, tmp_path):
    _, replies = provider
    replies.append((200, response({"query": "vegetarian dosa", "category": "light", "cuisine": "Made-up cuisine"})))
    with TestClient(create_app(tmp_path / "category.db")) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        result = client.post("/api/chat", headers={"Authorization": "Bearer " + token}, json={"message": "dosa under 500"}).json()
        assert result["action"] == "preview"
        search = next(e["arguments"] for e in result["events"] if e["name"] == "search_restaurants")
        assert "cuisine" not in search and search["query"] == "dosa"


@pytest.mark.parametrize("query", ["spicy choices", "vegetarian options", "meal suggestions"])
def test_generic_browsing_words_do_not_become_dish_filters(provider, tmp_path, query):
    _, replies = provider
    replies.append((200, response({"query": query})))
    with TestClient(create_app(tmp_path / "browsing.db")) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"]}).json()["token"]
        result = client.post("/api/chat", headers={"Authorization": "Bearer " + token}, json={"message": "Show spicy choices under 300 within 30 minutes"}).json()
        assert result["action"] == "choices" and result["choices"]
        search = next(e["arguments"] for e in result["events"] if e["name"] == "search_restaurants")
        assert not search.get("query")
        assert search["max_price"] == 300 and search["max_eta_minutes"] == 30
        assert search["min_spice"] == 4 and search["diet"] == "veg" and search["allergens"] == ["peanut"]
