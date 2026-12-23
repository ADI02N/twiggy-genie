"""Exercise the browser's HTTP/SSE contracts with isolated simulated orders."""
import json
import time

import pytest
from starlette.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "workflow.db", use_llm=False)) as client:
        yield client


def auth(client, **overrides):
    profile = {"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 500}
    response = client.post("/api/eval/token", json={**profile, **overrides})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def chat(client, headers, message):
    response = client.post("/api/chat", headers=headers, json={"message": message})
    assert response.status_code == 200
    return response.json()


def sse(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_prompt_stream_confirmation_and_tracking(client):
    headers = auth(client)
    events = sse(client.post("/api/chat", headers={**headers, "Accept": "text/event-stream"}, json={
        "message": "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I am vegetarian."
    }))
    assert events[-1]["type"] == "done"
    assert any(e["type"] == "delta" for e in events)
    tools = [e["name"] for e in events if e["type"] == "tool"]
    assert {"search_restaurants", "get_menu", "add_to_cart", "preview_order", "view_cart"} <= set(tools)
    preview = events[-1]["result"]
    assert preview["action"] == "preview"
    assert "place_order" not in tools
    cart = preview["cart"]
    assert cart["items"] and cart["total"] <= 300 and cart["eta_minutes"] <= 30
    for item in cart["items"]:
        assert item["dish"]["veg_type"] == "veg"
        assert "peanut" not in item["dish"]["allergens"]
        assert item["dish"]["spice_level"] >= 4
    placed = chat(client, headers, "yes")
    assert placed["action"] == "placed" and placed["cart"]["items"] == []
    oid = placed["order_id"]
    assert chat(client, headers, "track order")["action"] == "tracking"
    assert client.get(f"/api/orders/{oid}", headers=headers).json()["cart"] == cart
    # Repeated confirmation must never create another order.
    assert chat(client, headers, "yes")["action"] == "clarify"
    other = auth(client)
    assert client.get(f"/api/orders/{oid}", headers=other).status_code == 404
    assert client.delete(f"/api/orders/{oid}", headers=other).status_code == 404
    assert client.delete(f"/api/orders/{oid}", headers=headers).json()["status"] == "CANCELLED"
    terminal = sse(client.get(f"/api/orders/{oid}/events", headers=headers))
    assert terminal[-1]["status"] == "CANCELLED"


@pytest.mark.parametrize("edit,action", [
    ("make it two, no dairy", "refuse"),
    ("make it two, I am Jain", "refuse"),
    ("make it two under 300", "clarify"),
    ("make it two in 1 minute", "clarify"),
])
def test_quantity_edit_rechecks_new_restrictions(client, edit, action):
    headers = auth(client, city="Pune")
    initial = chat(client, headers, "paneer biryani")
    assert initial["action"] == "preview"
    changed = chat(client, headers, edit)
    assert changed["action"] == action
    assert changed["cart"] == initial["cart"]
    assert chat(client, headers, "yes")["action"] == "clarify"
    # A repeated quantity request must retain the newly stated safety restriction.
    if action == "refuse":
        assert chat(client, headers, "make it two")["action"] == "refuse"


def test_order_lifecycle_and_delivered_stream(client, monkeypatch):
    monkeypatch.setenv("TWIGGY_STATUS_SECONDS", "15")
    headers = auth(client)
    assert chat(client, headers, "something spicy under 300")["action"] == "preview"
    oid = chat(client, headers, "yes")["order_id"]
    commerce = client.app.state.commerce
    for step, status in enumerate(commerce.STATES):
        with commerce.db(True) as db:
            db.execute("UPDATE orders SET created=? WHERE id=?", (time.time() - step * 15 - .1, oid))
        assert client.get(f"/api/orders/{oid}", headers=headers).json()["status"] == status
    assert client.delete(f"/api/orders/{oid}", headers=headers).status_code == 409
    assert sse(client.get(f"/api/orders/{oid}/events", headers=headers))[-1]["status"] == "DELIVERED"


def test_account_and_frontend_assets(client):
    for path, content in [("/", "Genie chat"), ("/static/app.js", "text/event-stream"), ("/static/style.css", "@media"),
                          ("/static/assets/meal.svg", "<svg"), ("/static/assets/icons.svg", 'id="bag"'),
                          ("/static/assets/empty-bag.svg", "<svg")]:
        response = client.get(path)
        assert response.status_code == 200 and content in response.text
        if path=="/":assert response.headers["cache-control"]=="no-cache"
    account = {"email": "workflow@example.test", "password": "test-only-password", "profile": {"city": "Pune", "diet": "veg"}}
    assert client.post("/api/auth/signup", json=account).status_code == 200
    assert client.post("/api/auth/signup", json=account).status_code == 409
    assert client.post("/api/auth/login", json={**account, "password": "wrong"}).status_code == 401
    token = client.post("/api/auth/login", json=account).json()["token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.get("/api/profile", headers=headers).json()["diet"] == "veg"
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401
