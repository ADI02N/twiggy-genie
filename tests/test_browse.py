import pytest
from starlette.testclient import TestClient
from app.main import create_app
from app.commerce import Commerce


@pytest.fixture
def session(tmp_path):
    with TestClient(create_app(tmp_path/"browse.db",use_llm=False)) as client:
        token=client.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"]}).json()["token"]
        yield client,{"Authorization":"Bearer "+token},token


def test_discovery_preferences_require_authentication(session):
    c,_,_=session
    for path in ("/api/search/suggestions?query=do","/api/search/recent","/api/favourites"):
        assert c.get(path).status_code==401
    assert c.put("/api/favourites",json={"kind":"dish","item_id":"D1","saved":True}).status_code==401


def test_suggestions_respect_profile_request_rules_and_omit_untrusted_descriptions(session):
    c,h,_=session
    c.post("/api/chat",headers=h,json={"message":"something spicy under 300 within 30 minutes"})
    response=c.get("/api/search/suggestions",params={"query":"a","diet":"nonveg","max_price":5000,"max_eta_minutes":90},headers=h)
    assert response.json()=={"restaurants":[],"dishes":[]}
    response=c.get("/api/search/suggestions",params={"query":"pane","diet":"nonveg","max_price":5000,"max_eta_minutes":90},headers=h)
    assert response.headers["cache-control"]=="no-store" and '"description"' not in response.text
    data=response.json();assert data["dishes"] and len(data["dishes"])<=5 and len(data["restaurants"])<=5
    for dish in data["dishes"]:
        assert dish["veg_type"]=="veg" and "peanut" not in dish["allergens"]
        assert dish["price"]<=300 and dish["eta_minutes"]<=30 and dish["spice_level"]>=4
    assert all(r["city"]=="Bengaluru" for r in data["restaurants"])


def test_favourites_are_idempotent_owned_and_survive_reinitialization(session):
    c,h,token=session;commerce=c.app.state.commerce
    dish=c.get("/api/discovery",headers=h).json()["dishes"][0]
    for _ in range(2):
        response=c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":dish["id"],"saved":True})
        assert response.json()["favourites"]["dish"]==[dish["id"]]
    other=c.post("/api/eval/token",json={"city":"Bengaluru"}).json()["token"]
    assert not c.get("/api/favourites",headers={"Authorization":"Bearer "+other}).json()["items"]
    c.put("/api/favourites",headers={"Authorization":"Bearer "+other},json={"kind":"dish","item_id":dish["id"],"saved":False})
    fresh=Commerce(commerce.path)
    with fresh.db() as db:assert db.execute("SELECT count(*) FROM favourites WHERE uid=?",(fresh.auth(token),)).fetchone()[0]==1
    assert c.get("/api/discovery",headers=h).json()["favourites"]["dish"]==[dish["id"]]
    assert c.get("/api/favourites",headers=h).headers["cache-control"]=="no-store"
    c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":dish["id"],"saved":False})
    assert not c.get("/api/favourites",headers=h).json()["items"]


def test_saved_unavailable_items_remain_visible_but_are_not_recommended(session):
    c,h,_=session;commerce=c.app.state.commerce
    foreign=next(r for r in commerce.restaurants.values() if r["city"]!="Bengaluru")
    unsafe=next(d for d in commerce.dishes.values() if commerce.restaurants[d["restaurant_id"]]["city"]=="Bengaluru" and d["veg_type"]=="nonveg")
    for kind,item_id in (("restaurant",foreign["id"]),("dish",unsafe["id"])):
        assert c.put("/api/favourites",headers=h,json={"kind":kind,"item_id":item_id,"saved":True}).status_code==200
    data=c.get("/api/favourites",headers=h).json()
    assert len(data["items"])==2 and all(not item["available"] and item["reason"] for item in data["items"])
    assert '"description"' not in str(data)
    blocked=c.post("/api/cart/edit",headers=h,json={"mode":"add","dish_id":unsafe["id"],"quantity":1}).json()
    assert blocked["action"]=="blocked" and not blocked["cart"]["items"]


def test_closed_restaurant_page_reports_real_metadata_without_orderable_menu(session):
    c,h,_=session;commerce=c.app.state.commerce
    restaurant=next(r for r in commerce.restaurants.values() if r["city"]=="Bengaluru")
    restaurant["is_open"]=False
    data=c.get("/api/discovery",params={"restaurant_id":restaurant["id"]},headers=h).json()
    assert data["restaurant"]["is_open"] is False and data["restaurant"]["open_hours"]==restaurant["open_hours"]
    assert data["dishes"]==[] and "description" not in data["restaurant"]


def test_recent_searches_are_bounded_deduplicated_owned_and_clearable(session):
    c,h,_=session
    for i in range(10):c.post("/api/search/recent",headers=h,json={"query":"meal "+str(i)})
    c.post("/api/search/recent",headers=h,json={"query":"  MEAL   7 "})
    response=c.get("/api/search/recent",headers=h)
    queries=response.json()["queries"]
    assert len(queries)==8 and queries[0]=="MEAL 7" and "meal 7" not in queries and "meal 0" not in queries
    assert response.headers["cache-control"]=="no-store"
    other=c.post("/api/eval/token",json={"city":"Pune"}).json()["token"]
    assert c.get("/api/search/recent",headers={"Authorization":"Bearer "+other}).json()["queries"]==[]
    assert c.delete("/api/search/recent",headers={"Authorization":"Bearer "+other}).json()["queries"]==[]
    assert c.get("/api/search/recent",headers=h).json()["queries"]==queries
    assert c.delete("/api/search/recent",headers=h).json()["queries"]==[]


def test_browse_preferences_do_not_change_cart_or_invalidate_confirmation(session):
    c,h,_=session
    initial=c.post("/api/chat",headers=h,json={"message":"dosa under 500 within 40 minutes"}).json();assert initial["action"]=="preview"
    dish=initial["cart"]["items"][0]["dish"]
    c.put("/api/favourites",headers=h,json={"kind":"restaurant","item_id":dish["restaurant_id"],"saved":True})
    c.post("/api/search/recent",headers=h,json={"query":"dosa"})
    c.get("/api/search/suggestions?query=do",headers=h)
    assert c.get("/api/cart",headers=h).json()==initial["cart"]
    assert c.post("/api/chat",headers=h,json={"message":"yes"}).json()["action"]=="placed"


def test_browse_payload_validation_and_favourite_limit(session):
    c,h,token=session;commerce=c.app.state.commerce
    for payload in ({"kind":"user","item_id":"R001","saved":True},{"kind":"dish","item_id":"x","saved":"yes"},{"kind":"dish","item_id":"x","saved":True,"uid":"another-user"}):
        assert c.put("/api/favourites",headers=h,json=payload).status_code==422
    assert c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":"unknown","saved":True}).status_code==404
    assert c.post("/api/search/recent",headers=h,json={"query":"x"*101}).status_code==422
    user=commerce.auth(token);ids=list(commerce.dishes)
    with commerce.db(True) as db:db.executemany("INSERT INTO favourites VALUES (?,?,?,?)",[(user,"dish",item,1) for item in ids[:200]])
    assert c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":ids[200],"saved":True}).status_code==400
    assert c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":ids[0],"saved":True}).status_code==200


def test_address_book_is_owned_persistent_validated_and_bounded(session):
    c,h,token=session;payload={"label":"Home","address":"12 Demo Road","city":"Pune","lat":18.52,"lng":73.85}
    assert c.get("/api/addresses").status_code==401
    created=c.post("/api/addresses",headers=h,json=payload);assert created.status_code==201
    entry=created.json()["addresses"][0];aid=entry["id"]
    assert "uid" not in entry and created.headers["cache-control"]=="no-store"
    other=c.post("/api/eval/token",json={"city":"Pune"}).json()["token"];oh={"Authorization":"Bearer "+other}
    assert c.get("/api/addresses",headers=oh).json()["addresses"]==[]
    for method,path,value in (("put","",payload),("delete","",None),("post","/select",{})):
        kwargs={"headers":oh};
        if value is not None:kwargs["json"]=value
        assert getattr(c,method)("/api/addresses/"+aid+path,**kwargs).status_code==404
    for invalid in ({**payload,"label":" "},{**payload,"address":" "},{**payload,"city":"Unknown"},{**payload,"lng":None},{**payload,"lat":91},{**payload,"uid":"intruder"}):
        assert c.post("/api/addresses",headers=h,json=invalid).status_code==422
    assert c.put("/api/addresses/"+aid,headers=h,json={**payload,"label":"Work"}).json()["addresses"][0]["label"]=="Work"
    from app import browse
    fresh=Commerce(c.app.state.commerce.path)
    assert browse.addresses(fresh,fresh.auth(token))[0]["label"]=="Work"
    for i in range(9):assert c.post("/api/addresses",headers=h,json={**payload,"label":str(i)}).status_code==201
    assert c.post("/api/addresses",headers=h,json=payload).status_code==400
    assert len(c.delete("/api/addresses/"+aid,headers=h).json()["addresses"])==9


def test_saving_addresses_preserves_consent_but_activation_revalidates_profile_and_cart(session):
    c,h,_=session
    initial=c.post("/api/chat",headers=h,json={"message":"dosa under 500 within 40 minutes"}).json();assert initial["action"]=="preview"
    original=c.get("/api/profile",headers=h).json()
    entry=c.post("/api/addresses",headers=h,json={"label":"Work","address":"Other demo spot","city":"Bengaluru","lat":12.97,"lng":77.59}).json()["addresses"][0]
    assert c.get("/api/profile",headers=h).json()==original
    # A book-only edit must leave the existing confirmation valid.
    assert c.post("/api/chat",headers=h,json={"message":"yes"}).json()["action"]=="placed"
    c.post("/api/chat",headers=h,json={"message":"dosa under 500 within 40 minutes"})
    selected=c.post("/api/addresses/"+entry["id"]+"/select",headers=h,json={}).json()["profile"]
    assert selected["address"]==entry["address"] and selected["lat"]==12.97
    assert all(selected[key]==original[key] for key in ("diet","allergens","budget"))
    assert c.get("/api/session",headers=h).json()["preview"] is None
    assert c.post("/api/chat",headers=h,json={"message":"yes"}).json()["action"]!="placed"
    foreign=c.post("/api/addresses",headers=h,json={"label":"Home","address":"Pune demo","city":"Pune"}).json()["addresses"][-1]
    c.post("/api/addresses/"+foreign["id"]+"/select",headers=h,json={})
    assert not c.get("/api/cart",headers=h).json()["items"]
    assert c.get("/api/profile",headers=h).json()["city"]=="Pune"


def test_personal_sections_use_owned_tastes_and_all_effective_filters(session):
    c,h,_=session
    initial=c.get("/api/discovery",headers=h).json();assert initial["sections"]
    assert initial["sections"][0]["title"]=="Picked for your food preferences"
    dish=initial["sections"][0]["dishes"][0]
    c.put("/api/favourites",headers=h,json={"kind":"dish","item_id":dish["id"],"saved":True})
    data=c.get("/api/discovery",headers=h).json()
    assert data["sections"][0]["title"]=="Inspired by your tastes"
    assert all(d["cuisine"]==dish["cuisine"] for d in data["sections"][0]["dishes"])
    other=c.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg"}).json()["token"]
    assert c.get("/api/discovery",headers={"Authorization":"Bearer "+other}).json()["sections"][0]["title"]=="Picked for your food preferences"
    c.post("/api/chat",headers=h,json={"message":"something spicy under 300 within 30 minutes"})
    response=c.get("/api/discovery?max_price=250&diet=nonveg",headers=h);data=response.json()
    for section in data["sections"]:
        for d in section["dishes"]:
            assert d["price"]<=250 and d["eta_minutes"]<=30 and d["veg_type"]=="veg" and d["spice_level"]>=4
            assert "peanut" not in d["allergens"] and d["id"] in data["recommendation_reasons"]
    assert c.get("/api/discovery?query=dosa",headers=h).json()["sections"]==[]


def test_comparison_revalidates_eligibility_without_mutating_checkout(session):
    c,h,_=session;commerce=c.app.state.commerce
    assert c.get("/api/compare?ids=x").status_code==401
    initial=c.post("/api/chat",headers=h,json={"message":"dosa under 500 within 40 minutes"}).json()
    selected=initial["cart"]["items"][0]["dish"]
    dishes=c.get("/api/discovery",headers=h).json()["dishes"];other=next(d for d in dishes if d["id"]!=selected["id"])
    ids=selected["id"]+","+other["id"]
    response=c.get("/api/compare",params={"ids":ids},headers=h);data=response.json()
    assert response.headers["cache-control"]=="no-store" and len(data["dishes"])==2
    assert data["cart_total"]==initial["cart"]["total"] and not data["unavailable"]
    assert any("Proposed cart" in reason for reason in data["recommendation_reasons"][selected["id"]])
    assert c.get("/api/cart",headers=h).json()==initial["cart"]
    assert c.post("/api/chat",headers=h,json={"message":"yes"}).json()["action"]=="placed"
    unsafe=next(d for d in commerce.dishes.values() if d["veg_type"]=="nonveg")
    data=c.get("/api/compare",params={"ids":unsafe["id"]},headers=h).json();assert data["dishes"]==[] and data["unavailable"]==[unsafe["id"]]
    for value in ("",ids+","+ids,selected["id"]+","+selected["id"]):assert c.get("/api/compare",params={"ids":value},headers=h).status_code==400
    assert c.get("/api/compare?ids=missing",headers=h).status_code==404
    commerce.restaurants[selected["restaurant_id"]]["is_open"]=False
    assert not c.get("/api/compare",params={"ids":selected["id"]},headers=h).json()["dishes"]
