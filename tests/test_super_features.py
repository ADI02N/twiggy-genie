"""Tests for cart pairings, real IST hours status, and owner-scoped simulated tracking map."""
import pytest
from starlette.testclient import TestClient

from app import browse
from app.main import create_app


@pytest.fixture
def env(tmp_path):
    with TestClient(create_app(tmp_path / "super.db", use_llm=False)) as client:
        token = client.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500},
        ).json()["token"]
        yield client, {"Authorization": "Bearer " + token}, token, client.app.state.commerce


def test_order_map_is_owner_scoped_simulated_and_handles_coordinates(env):
    c, h, token, _ = env
    assert c.get("/api/orders/TG-NONE/map").status_code == 401
    # Place one simulated order
    p = c.post("/api/chat", headers=h, json={"message": "dosa under 500 within 40 minutes"}).json()
    assert p["action"] == "preview"
    placed = c.post("/api/chat", headers=h, json={"message": "yes"}).json()
    oid = placed["order_id"]

    # Another user must NOT read this order's map (404)
    other = c.post("/api/eval/token", json={"city": "Bengaluru"}).json()["token"]
    assert c.get(f"/api/orders/{oid}/map", headers={"Authorization": "Bearer " + other}).status_code == 404

    res = c.get(f"/api/orders/{oid}/map", headers=h)
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    data = res.json()
    assert data["simulated"] is True and data["delivery"]["approximate"] is True
    assert data["restaurants"] and "lat" in data["restaurants"][0] and "lng" in data["restaurants"][0]

    # Setting explicit coordinates switches approximate to False
    prof = c.get("/api/profile", headers=h).json()
    c.put("/api/profile", headers=h, json={**prof, "lat": 12.95, "lng": 77.62})
    exact = c.get(f"/api/orders/{oid}/map", headers=h).json()
    assert exact["delivery"]["approximate"] is False
    assert exact["delivery"]["lat"] == 12.95 and exact["delivery"]["lng"] == 77.62


def test_cart_pairings_stay_same_restaurant_and_respect_hard_rules(env):
    c, h, token, commerce = env
    uid = commerce.auth(token)
    r = next(r for r in commerce.restaurants.values() if r["city"] == "Bengaluru" and r["is_open"])
    d = next(d for d in commerce.by_restaurant[r["id"]] if not commerce.unsafe(d, commerce.profile(uid)))
    commerce.change_cart(uid, d["id"], 1, "add")

    summary = c.get("/api/cart/summary", headers=h).json()["cart_analysis"]
    pairings = summary["pairings"]
    assert len(pairings) <= 3
    for p in pairings:
        assert p["restaurant_id"] == r["id"]
        assert p["id"] != d["id"]
        assert p["veg_type"] == "veg" and "peanut" not in p["allergens"]

    # Hard budget equal to current item total leaves 0 remaining -> no pairings offered.
    st = commerce.chat_state(uid)
    st["max_total"] = summary["total"]
    commerce.chat_state(uid, st)
    assert c.get("/api/cart/summary", headers=h).json()["cart_analysis"]["pairings"] == []


def test_hours_status_computes_honest_ist_schedule(env):
    c, h, _, commerce = env
    assert browse.hours_status("10:00-23:00")
    assert browse.hours_status("invalid") == ""
    assert browse.hours_status(None) == ""
    r = next(r for r in commerce.restaurants.values() if r["city"] == "Bengaluru" and r["is_open"])
    data = c.get("/api/discovery", params={"restaurant_id": r["id"]}, headers=h).json()
    assert "hours_status" in data["restaurant"] and data["restaurant"]["hours_status"]


def test_budget_fix_suggests_minimal_reduction_under_hard_limit(env):
    c, h, token, commerce = env
    uid = commerce.auth(token)
    r = next(r for r in commerce.restaurants.values() if r["city"] == "Bengaluru" and r["is_open"])
    d = next(d for d in commerce.by_restaurant[r["id"]] if not commerce.unsafe(d, commerce.profile(uid)))
    commerce.change_cart(uid, d["id"], 2, "add")
    st = commerce.chat_state(uid)
    st["max_total"] = d["price"]
    commerce.chat_state(uid, st)
    analysis = c.get("/api/cart/summary", headers=h).json()["cart_analysis"]
    assert analysis["hard_budget"]["over"] is True
    fix = analysis["budget_fix"]
    assert fix is not None and fix["dish_id"] == d["id"] and fix["to_qty"] == 1
    assert fix["proposed_total"] == d["price"] and fix["mode"] == "set"


def test_veg_type_filter_never_overrides_saved_diet(env):
    c, h, _, _ = env
    # Saved profile is Vegetarian -> filtering veg_type=nonveg MUST return zero dishes.
    veg_try = c.get("/api/discovery", params={"veg_type": "nonveg"}, headers=h).json()
    assert veg_try["restaurants"] == [] and veg_try["dishes"] == []

    # A Non-vegetarian user gets only genuine non-veg dishes.
    nv_token = c.post("/api/eval/token", json={"city": "Bengaluru", "diet": "nonveg"}).json()["token"]
    nv_res = c.get("/api/discovery", params={"veg_type": "nonveg"}, headers={"Authorization": "Bearer " + nv_token}).json()
    assert nv_res["dishes"] and all(d["veg_type"] == "nonveg" for d in nv_res["dishes"])


def test_city_mismatch_names_actual_other_cities_without_switching(env):
    c, h, _, commerce = env
    # Find a dish that exists in another city but not in Bengaluru.
    sample = next(
        d for d in commerce.dishes.values()
        if commerce.restaurants[d["restaurant_id"]]["city"] != "Bengaluru"
        and not any(
            d["name"].lower() == x["name"].lower()
            for x in commerce.dishes.values()
            if commerce.restaurants[x["restaurant_id"]]["city"] == "Bengaluru"
        )
    )
    other_city = commerce.restaurants[sample["restaurant_id"]]["city"]
    res = c.get("/api/discovery", params={"query": sample["name"]}, headers=h).json()
    assert res["empty_state"]["kind"] == "city_mismatch"
    assert other_city in res["empty_state"]["summary"]
    assert c.get("/api/profile", headers=h).json()["city"] == "Bengaluru"
