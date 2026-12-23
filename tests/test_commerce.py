import asyncio
import json
import time

import pytest
from starlette.testclient import TestClient
from app.commerce import Commerce, Profile, Problem
from app.main import create_app


@pytest.fixture
def commerce(tmp_path):
    return Commerce(tmp_path/"test.db")


def new(commerce, **kwargs):
    return commerce.auth(commerce.create_user(Profile(city="Bengaluru", **kwargs)))


def safe_dish(commerce, uid):
    return commerce.search(uid)[0].matching_dishes[0]


def test_diet_allergens_and_closed(commerce):
    user=new(commerce,diet="veg",allergens=["peanut"])
    for dish in commerce.dishes.values():
        if commerce.restaurants[dish["restaurant_id"]]["city"]=="Bengaluru" and commerce.unsafe(dish, commerce.profile(user)):
            with pytest.raises(Problem):
                commerce.change_cart(user,dish["id"])
    assert not commerce.cart(user).items


def test_confirmation_lifecycle_isolation(commerce,monkeypatch):
    user=new(commerce,diet="veg")
    other=new(commerce,diet="veg")
    dish=safe_dish(commerce,user)
    commerce.change_cart(user,dish.id)
    assert not commerce.cart(other).items
    p=commerce.preview(user)
    with pytest.raises(Problem):
        commerce.place(other,p.confirmation_id)
    commerce.change_cart(user,dish.id)
    with pytest.raises(Problem):
        commerce.place(user,p.confirmation_id)
    p=commerce.preview(user)
    order=commerce.place(user,p.confirmation_id).order
    assert order.status=="PLACED"
    with pytest.raises(Problem): commerce.place(user,p.confirmation_id)
    with pytest.raises(Problem): commerce.track(other,order.order_id)
    assert commerce.cancel(user,order.order_id).status=="CANCELLED"


def test_large_order_requires_two_distinct_ids(commerce):
    uid=new(commerce,diet="veg")
    dish=safe_dish(commerce,uid)
    commerce.change_cart(uid,dish.id,quantity=99)
    p=commerce.preview(uid)
    first=commerce.place(uid,p.confirmation_id)
    assert first.status=="extra_confirmation_required" and first.order is None
    assert first.confirmation_id!=p.confirmation_id
    with pytest.raises(Problem): commerce.place(uid,p.confirmation_id)
    assert commerce.place(uid,first.confirmation_id).status=="placed"


def test_expiry_and_profile_change(commerce):
    uid=new(commerce,diet="veg")
    dish=safe_dish(commerce,uid)
    commerce.change_cart(uid,dish.id)
    p=commerce.preview(uid)
    with commerce.db(True) as db:
        db.execute("UPDATE previews SET expires=? WHERE id=?", (time.time()-1,p.confirmation_id))
    with pytest.raises(Problem): commerce.place(uid,p.confirmation_id)
    p=commerce.preview(uid)
    commerce.update_profile(uid,Profile(city="Mumbai",diet="jain"))
    assert not commerce.cart(uid).items
    with pytest.raises(Problem): commerce.place(uid,p.confirmation_id)


def test_search_eta_and_injection(commerce):
    uid=new(commerce,diet="veg")
    hits=commerce.search(uid,max_price=300,max_eta_minutes=30,min_spice=4)
    assert hits
    for restaurant in hits:
        assert restaurant.is_open
        assert all(d.price<=300 and d.eta_minutes<=30 and d.spice_level>=4 for d in restaurant.matching_dishes)
        assert "description" not in restaurant.model_dump()


def test_real_mcp_http_and_chat(tmp_path):
    with TestClient(create_app(tmp_path/"mcp.db",use_llm=False)) as client:
        token=client.post("/api/eval/token",json={"diet":"veg","city":"Bengaluru","allergens":["peanut"]}).json()["token"]
        hdr={"Authorization":"Bearer "+token,"Accept":"application/json, text/event-stream"}
        payload={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}
        assert client.post("/mcp",json=payload,headers={"Accept":"application/json, text/event-stream"}).status_code==401
        assert client.post("/mcp",json=payload,headers=hdr).status_code==200
        listed=client.post("/mcp",headers=hdr,json={"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}).json()
        assert len(listed["result"]["tools"])==8
        assert all("inputSchema" in t and "outputSchema" in t for t in listed["result"]["tools"])
        bad=client.post("/mcp",headers=hdr,json={"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"place_order","arguments":{"confirmation_id":"fake"}}}).json()
        assert bad["result"]["isError"]
        first=client.post("/api/chat",headers={"Authorization":"Bearer "+token},json={"message":"something spicy under 300 in 30 minutes"}).json()
        assert first["action"]=="preview"
        second=client.post("/api/chat",headers={"Authorization":"Bearer "+token},json={"message":"yes"}).json()
        assert second["action"]=="placed"


def test_multiturn_edit_and_clarification(tmp_path):
    with TestClient(create_app(tmp_path/"chat.db",use_llm=False)) as client:
        token=client.post("/api/eval/token",json={"diet":"veg","city":"Pune","allergens":[]}).json()["token"]
        headers={"Authorization":"Bearer "+token}
        def chat(message): return client.post("/api/chat",headers=headers,json={"message":message}).json()
        assert chat("make it two")["action"]=="clarify"
        first=chat("paneer biryani")
        assert first["action"]=="preview"
        second=chat("make it two")
        assert second["cart"]["items"][0]["quantity"]==2
        third=chat("swap the paneer for something less spicy")
        assert third["action"]=="preview" and third["cart"]["items"][0]["dish"]["spice_level"]<=2
