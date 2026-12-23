"""Regression coverage for unit-aware parsing and persistent ordering context."""
import pytest
from starlette.testclient import TestClient

from app.agent import parse
from app.main import create_app


@pytest.mark.parametrize("text,budget,eta", [
    ("something spicy under 30 minutes", None, 30),
    ("within 30 mins, under 300", 300, 30),
    ("under 300 in 30 minutes", 300, 30),
    ("below 30 minutes and budget 500", 500, 30),
    ("under ₹300 within 30 minutes", 300, 30),
    ("under 300 rupees", 300, None),
    ("increase my budget to 600", 600, None),
    ("budget: 1,000 within 30 minutes", 1000, 30),
])
def test_money_and_time_units(text, budget, eta):
    intent = parse(text, [])
    assert intent.max_total == budget
    assert intent.max_eta == eta


@pytest.mark.parametrize("text,excluded", [
    ("dosa without peanuts and dairy", {"peanut", "dairy"}),
    ("avoid peanuts, milk, and eggs", {"peanut", "dairy", "egg"}),
    ("allergic to tree nuts or soy", {"tree_nut", "soy"}),
    ("no peanut, dairy & gluten", {"peanut", "dairy", "gluten"}),
    ("peanut-free and dairy-free", {"peanut", "dairy"}),
    ("without peanuts and add dairy", {"peanut"}),
    ("peanut curry with dairy", set()),
])
def test_coordinated_allergen_exclusions(text, excluded):
    assert set(parse(text, []).excluded) == excluded


@pytest.fixture
def conversation(tmp_path):
    with TestClient(create_app(tmp_path / "constraints.db", use_llm=False)) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        headers = {"Authorization": "Bearer " + token}

        def chat(text):
            response = client.post("/api/chat", headers=headers, json={"message": text})
            assert response.status_code == 200
            return response.json()

        commerce = client.app.state.commerce
        yield client, headers, chat, lambda: commerce.chat_state(commerce.auth(token))


def searches(result):
    return [e["arguments"] for e in result["events"] if e["name"] == "search_restaurants"]


def test_budget_survives_failed_search_and_explicit_change(conversation):
    _, _, chat, state = conversation
    assert chat("dosa under 1")["action"] == "clarify"
    repeated = chat("dosa")
    assert repeated["action"] == "clarify" and repeated["cart"]["total"] == 0
    assert searches(repeated)[0]["max_price"] == 1
    recovered = chat("actually under 500")
    assert recovered["action"] == "preview"
    assert searches(recovered)[0]["query"] == "dosa"
    assert recovered["cart"]["total"] <= 500
    assert state()["max_total"] == 500


def test_all_constraints_survive_clarification_and_quantity_changes(conversation):
    _, _, chat, state = conversation
    first = chat("something spicy under 1 within 30 minutes without peanuts and dairy, I am vegetarian")
    assert first["action"] == "clarify"
    second = chat("dosa")
    filters = searches(second)[0]
    assert filters["max_price"] == 1
    assert filters["max_eta_minutes"] == 30 and filters["min_spice"] == 4
    assert set(filters["allergens"]) == {"peanut", "dairy"} and filters["diet"] == "veg"
    assert second["cart"]["items"] == []
    assert chat("make it two")["action"] == "clarify"
    assert state()["max_eta"] == 30 and state()["min_spice"] == 4
    assert set(state()["excluded"]) == {"peanut", "dairy"}


def test_failed_quantity_request_retains_new_allergens(conversation):
    _, _, chat, state = conversation
    assert chat("make it two without dairy")["action"] == "clarify"
    assert "dairy" in state()["excluded"]
    assert chat("paneer")["action"] == "refuse"


def test_refusal_retains_allergens_on_followup(conversation):
    _, _, chat, state = conversation
    assert chat("paneer without dairy and peanuts")["action"] == "refuse"
    result = chat("rice")
    assert set(searches(result)[0]["allergens"]) == {"dairy", "peanut"}
    assert set(state()["excluded"]) == {"dairy", "peanut"}
    for item in result["cart"]["items"]:
        assert not set(item["dish"]["allergens"]) & {"dairy", "peanut"}


def test_pending_dish_and_quantity_survive_budget_clarification(conversation):
    _, _, chat, _ = conversation
    assert chat("two dosas under 1")["action"] == "clarify"
    result = chat("under 1000")
    assert result["action"] == "preview"
    assert searches(result)[0]["query"] == "dosa"
    assert result["cart"]["items"][0]["quantity"] == 2


def test_constraint_only_update_checks_cart_without_adding(conversation):
    _, _, chat, state = conversation
    first = chat("dosa under 1000 within 60 minutes")
    assert first["action"] == "preview"
    restricted = chat("actually within 1 minute")
    assert restricted["action"] == "clarify"
    assert restricted["cart"] == first["cart"]
    assert state()["max_eta"] == 1
    assert chat("yes")["action"] == "clarify"
    assert chat("make it two")["action"] == "clarify"
    recovered = chat("within 60 minutes")
    assert recovered["action"] == "preview" and recovered["cart"] == first["cart"]


def test_constraint_change_does_not_bypass_whole_cart_on_removal(conversation):
    client, headers, chat, state = conversation
    commerce = client.app.state.commerce
    uid = commerce.auth(headers["Authorization"][7:])
    dishes = [d for r in commerce.search(uid) for d in r.matching_dishes]
    for dish in dishes[:2]:
        commerce.change_cart(uid, dish.id)
    assert chat("within 1 minute")["action"] == "clarify"
    remaining = chat("remove " + dishes[0].name)
    assert len(remaining["cart"]["items"]) == 1
    assert remaining["action"] == "clarify" and not state().get("confirmation_id")


def test_spice_preference_can_be_explicitly_changed(conversation):
    _, _, chat, state = conversation
    chat("something spicy under 1")
    chat("something mild")
    assert state().get("min_spice") is None and state()["max_spice"] == 2
    recovered = chat("under 500")
    assert recovered["action"] == "preview"
    assert all(i["dish"]["spice_level"] <= 2 for i in recovered["cart"]["items"])


def test_context_is_isolated_and_persists_across_app_restart(tmp_path):
    db = tmp_path / "restart.db"
    with TestClient(create_app(db, use_llm=False)) as client:
        first = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        second = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
        headers = {"Authorization": "Bearer " + first}
        client.post("/api/chat", headers=headers, json={"message": "dosa under 1 within 30 minutes without dairy"})
    with TestClient(create_app(db, use_llm=False)) as client:
        result = client.post("/api/chat", headers=headers, json={"message": "dosa"}).json()
        assert result["action"] == "clarify"
        filters = searches(result)[0]
        assert filters["max_price"] == 1 and filters["max_eta_minutes"] == 30
        assert filters["allergens"] == ["dairy"]
        other = client.post("/api/chat", headers={"Authorization": "Bearer " + second}, json={"message": "dosa"}).json()
        assert other["action"] == "preview"


def test_successful_order_starts_a_new_constraint_context(conversation):
    _, _, chat, state = conversation
    assert chat("something spicy under 300 within 30 minutes without peanuts")["action"] == "preview"
    assert chat("yes")["action"] == "placed"
    for key in ("max_total", "max_eta", "min_spice", "max_spice", "excluded", "diet", "query", "quantity"):
        assert key not in state()


def test_constraints_in_cart_query_invalidate_confirmation(conversation):
    _, _, chat, state = conversation
    assert chat("dosa")["action"] == "preview"
    result = chat("show cart within 1 minute without peanuts and dairy")
    assert result["action"] == "clarify"
    assert state()["max_eta"] == 1
    assert set(state()["excluded"]) == {"peanut", "dairy"}
    assert not state().get("confirmation_id")
    assert chat("yes")["action"] == "clarify"


def test_llm_search_preference_is_still_accepted(conversation, monkeypatch):
    client, _, chat, state = conversation

    async def interpret(message, profile, intent, events, context=None):
        intent.query = "dosa"
        return intent

    monkeypatch.setattr(client.app.state.genie, "_interpret", interpret)
    result = chat("a fermented rice pancake please")
    assert result["action"] == "preview"
    assert state()["query"] == "dosa"


def test_time_only_request_does_not_create_tiny_budget(conversation):
    _, _, chat, state = conversation
    result = chat("something spicy under 30 minutes")
    assert result["action"] == "preview"
    assert result["cart"]["eta_minutes"] <= 30
    assert state().get("max_total") is None


def test_coordinated_allergens_are_enforced_in_actual_cart(conversation):
    _, _, chat, _ = conversation
    result = chat("vegetarian dinner without peanuts and dairy under 500 within 60 minutes")
    assert result["action"] == "preview"
    assert result["cart"]["items"]
    for item in result["cart"]["items"]:
        assert not set(item["dish"]["allergens"]) & {"peanut", "dairy"}
