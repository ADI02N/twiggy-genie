import pytest
from starlette.testclient import TestClient

from app.main import create_app


@pytest.fixture
def session(tmp_path):
    with TestClient(create_app(tmp_path/"discovery.db",use_llm=False)) as c:
        token=c.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":1000}).json()["token"]
        yield c,{"Authorization":"Bearer "+token}


def test_discovery_is_authenticated_filtered_and_never_leaks_descriptions(session):
    c,h=session
    assert c.get("/api/discovery").status_code==401
    response=c.get("/api/discovery?limit=20&max_price=300&max_eta_minutes=30&min_rating=4",headers=h)
    assert response.status_code==200 and response.headers["cache-control"]=="no-store"
    data=response.json();assert data["restaurants"] and data["dishes"]
    for r in data["restaurants"]:
        assert r["city"]=="Bengaluru" and r["rating"]>=4 and r["is_open"]
        for d in r["matching_dishes"]:
            assert d["veg_type"]=="veg" and "peanut" not in d["allergens"]
            assert d["price"]<=300 and d["eta_minutes"]<=30
    assert '"description"' not in response.text
    assert set(data["recommendation_reasons"])=={d["id"] for d in data["dishes"]}
    r=data["restaurants"][0]
    menu=c.get("/api/discovery",params={"restaurant_id":r["id"],"max_price":300,"max_eta_minutes":30},headers=h).json()
    assert menu["restaurant"]["id"]==r["id"] and menu["dishes"]
    assert all(d["restaurant_id"]==r["id"] for d in menu["dishes"])


def test_browse_filters_cannot_relax_active_request_rules_or_change_consent(session):
    c,h=session
    first=c.post("/api/chat",headers=h,json={"message":"something spicy under 300 within 30 minutes"}).json()
    assert first["action"]=="preview"
    data=c.get("/api/discovery?limit=20&max_price=1000&max_eta_minutes=100&diet=nonveg",headers=h).json()
    assert data["dishes"]
    for d in data["dishes"]:
        assert d["veg_type"]=="veg" and "peanut" not in d["allergens"]
        assert d["price"]<=300 and d["eta_minutes"]<=30 and d["spice_level"]>=4
    assert c.get("/api/cart",headers=h).json()==first["cart"]
    assert c.post("/api/chat",headers=h,json={"message":"yes"}).json()["action"]=="placed"


def test_direct_catalog_add_uses_mcp_and_merges_quantities_without_prior_chat(session):
    c,h=session
    dish=c.get("/api/discovery?max_price=300",headers=h).json()["dishes"][0]
    for quantity in (1,2):
        result=c.post("/api/cart/edit",headers=h,json={"mode":"add","dish_id":dish["id"],"quantity":1}).json()
        assert result["action"]=="preview" and result["cart"]["items"][0]["quantity"]==quantity
        assert result["cart"]["total"]==quantity*dish["price"]
        assert {"get_menu","add_to_cart","preview_order"}.issubset({e["name"] for e in result["events"]})
        assert not any(e["type"]=="model" for e in result["events"])


def test_catalog_add_cannot_exceed_remembered_budget(session):
    c,h=session
    first=c.post("/api/chat",headers=h,json={"message":"something spicy under 300 within 30 minutes"}).json()
    dish=first["cart"]["items"][0]["dish"]
    result=c.post("/api/cart/edit",headers=h,json={"mode":"add","dish_id":dish["id"],"quantity":300//dish["price"]}).json()
    assert result["action"]=="clarify" and result["cart"]==first["cart"]


def test_catalog_add_revalidates_delivery_city_profile_and_missing_items(session):
    c,h=session;commerce=c.app.state.commerce
    other=next(d for d in commerce.dishes.values() if commerce.restaurants[d["restaurant_id"]]["city"]!="Bengaluru")
    unsafe=next(d for d in commerce.dishes.values() if commerce.restaurants[d["restaurant_id"]]["city"]=="Bengaluru" and d["veg_type"]=="nonveg")
    for dish_id in (other["id"],unsafe["id"],"missing-dish"):
        response=c.post("/api/cart/edit",headers=h,json={"mode":"add","dish_id":dish_id,"quantity":1})
        assert response.status_code==200
        result=response.json();assert result["action"]=="blocked" and not result["cart"]["items"]
    assert c.get("/api/discovery",params={"restaurant_id":other["restaurant_id"]},headers=h).status_code==404


def test_custom_filters_intersect_saved_rules_on_restaurants_and_menus(session):
    c,h=session
    params={"max_price":475,"max_eta_minutes":42,"min_rating":3.2,"diet":"nonveg","allergens":"soy,dairy","min_spice":2,"max_spice":4,"limit":20}
    data=c.get("/api/discovery",params=params,headers=h).json()
    assert data["restaurants"] and data["dishes"]
    for restaurant in data["restaurants"]:
        assert restaurant["rating"]>=3.2
        menu=c.get("/api/discovery",params={**params,"restaurant_id":restaurant["id"]},headers=h).json()
        for dish in restaurant["matching_dishes"]+menu["dishes"]:
            assert dish["veg_type"]=="veg" and not set(dish["allergens"]) & {"peanut","soy","dairy"}
            assert dish["price"]<=475 and dish["eta_minutes"]<=42 and 2<=dish["spice_level"]<=4
        assert all(dish["rating"]>=3.2 for dish in menu["dishes"])
    assert not c.get("/api/cart",headers=h).json()["items"]
