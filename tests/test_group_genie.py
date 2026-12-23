"""Tests for deterministic Group Genie planner and reuse of app.groups checkout."""
import pytest
from starlette.testclient import TestClient

from app import group_genie
from app.main import create_app


@pytest.fixture
def client_env(tmp_path):
    with TestClient(create_app(tmp_path / "group_genie.db", use_llm=False)) as client:
        token = client.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "nonveg", "allergens": [], "budget": 500},
        ).json()["token"]
        yield client, {"Authorization": "Bearer " + token}, token, client.app.state.commerce


def test_parse_group_request_exact_prompt_and_unit_safety():
    spec = group_genie.parse_group_request(
        "Dinner for 4 under ₹1200, one Jain, one peanut allergy, two like spicy."
    )
    assert spec is not None
    assert spec["headcount"] == 4
    assert spec["budget"] == 1200
    assert sum(1 for s in spec["seats"] if s["diet"] == "jain") == 1
    assert sum(1 for s in spec["seats"] if "peanut" in s["allergens"]) == 1
    assert sum(1 for s in spec["seats"] if s["min_spice"] == 4) == 2

    # Arrival time must never be mistaken for a rupee budget.
    timed = group_genie.parse_group_request("Dinner for 3 within 30 minutes")
    assert timed is not None and timed["headcount"] == 3 and timed["budget"] is None

    # Regular single-order quantity request must not trigger Group Genie.
    assert group_genie.parse_group_request("make it 2 dosas") is None


def test_group_genie_plans_deterministically_without_mutating_cart(client_env):
    c, h, _, commerce = client_env
    reply = c.post(
        "/api/chat",
        headers=h,
        json={"message": "Dinner for 4 under ₹1200, one Jain, one peanut allergy, two like spicy."},
    ).json()
    assert reply["action"] == "group_plan"
    assert reply["cart"]["items"] == []
    plan = reply["group_plan"]
    assert plan["possible"] is True
    assert len(plan["assignments"]) == 4
    assert plan["total"] <= 1200
    # All dishes must come from ONE open restaurant in Bengaluru.
    rid = plan["restaurant_id"]
    assert commerce.restaurants[rid]["city"] == "Bengaluru"
    assert commerce.restaurants[rid]["is_open"] is True
    for seat in plan["assignments"]:
        assert commerce.dishes[seat["dish_id"]]["restaurant_id"] == rid
        assert seat["reasons"]
    # Verify per-person constraints accurately.
    jain_seat = next(s for s in plan["assignments"] if s["label"] == "Jain")
    assert jain_seat["veg_type"] == "veg" and jain_seat["jain_friendly"] is True
    peanut_seat = next(s for s in plan["assignments"] if s["label"] == "No peanut")
    assert "peanut" not in peanut_seat["allergens"]
    spicy_seats = [s for s in plan["assignments"] if s["label"] == "Spicy"]
    assert len(spicy_seats) == 2 and all(s["spice_level"] >= 4 for s in spicy_seats)


def test_group_genie_refuses_impossible_requests_without_relaxing_rules(client_env):
    c, h, _, _ = client_env
    tiny = c.post("/api/chat", headers=h, json={"message": "Dinner for 4 under ₹10, one Jain"}).json()
    assert tiny["action"] == "clarify" and tiny["cart"]["items"] == []
    assert "Nothing was added or relaxed" in tiny["message"]

    too_many = c.post("/api/chat", headers=h, json={"message": "Dinner for 10 under ₹5000"}).json()
    assert too_many["action"] == "clarify" and "up to 8" in too_many["message"]

    mismatch = c.post("/api/chat", headers=h, json={"message": "Dinner for 2 under ₹2000, three Jain"}).json()
    assert mismatch["action"] == "clarify" and "3 individual preferences" in mismatch["message"]


def test_group_genie_apply_reuses_groups_mcp_preview_and_isolates_users(client_env):
    c, h, _, _ = client_env
    other = c.post("/api/eval/token", json={"city": "Bengaluru"}).json()["token"]
    oh = {"Authorization": "Bearer " + other}

    plan_res = c.post(
        "/api/chat",
        headers=h,
        json={"message": "Dinner for 4 under ₹1200, one Jain, one peanut allergy, two like spicy."},
    ).json()
    assert plan_res["action"] == "group_plan"
    expected_total = plan_res["group_plan"]["total"]

    # Another user must not be able to apply this user's stored plan.
    assert c.post("/api/groups/plan/apply", headers=oh).status_code == 404

    # Explicit apply creates a real group draft, prepares through MCP, and stops at preview (never places).
    applied = c.post("/api/groups/plan/apply", headers=h)
    assert applied.status_code == 200 and applied.headers["cache-control"] == "no-store"
    data = applied.json()
    assert data["action"] == "preview"
    assert data["cart"]["total"] == expected_total
    assert data["order_id"] is None
    assert data["group_id"]
    listed = c.get("/api/groups", headers=h).json()
    assert any(g["id"] == data["group_id"] and not g["closed"] for g in listed)

    # Confirming explicitly places the simulated order and closes the group draft.
    placed = c.post("/api/chat", headers=h, json={"message": "yes"}).json()
    assert placed["action"] == "placed"
    listed_after = c.get("/api/groups", headers=h).json()
    assert any(g["id"] == data["group_id"] and g["closed"] and g["order_id"] == placed["order_id"] for g in listed_after)


def test_group_genie_high_value_requires_second_confirmation(client_env):
    c, h, _, commerce = client_env
    # Check deterministic apply still honours the >₹2,000 second-confirmation gate when total exceeds ₹2,000.
    plan_res = c.post("/api/chat", headers=h, json={"message": "Dinner for 8 under ₹10000"}).json()
    if plan_res["action"] == "group_plan" and plan_res["group_plan"]["total"] > 2000:
        applied = c.post("/api/groups/plan/apply", headers=h).json()
        assert applied["action"] == "preview"
        first_yes = c.post("/api/chat", headers=h, json={"message": "yes"}).json()
        assert first_yes["action"] == "extra_confirmation"
        second_yes = c.post("/api/chat", headers=h, json={"message": "yes"}).json()
        assert second_yes["action"] == "placed"
