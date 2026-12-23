import concurrent.futures
from datetime import datetime

import pytest
from starlette.testclient import TestClient

from app.commerce import CartChange, Problem, Profile
from app.language import time_recommendation
from app.main import create_app


@pytest.fixture
def app_client(tmp_path):
    with TestClient(create_app(tmp_path/"features.db",use_llm=False)) as c:
        yield c


def user(c,**kwargs):
    token=c.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg",**kwargs}).json()["token"]
    return {"Authorization":"Bearer "+token}


def chat(c,h,text):
    r=c.post("/api/chat",headers=h,json={"message":text})
    assert r.status_code==200,r.text
    return r.json()


def edit(c,h,**data):
    r=c.post("/api/cart/edit",headers=h,json=data)
    assert r.status_code==200,r.text
    return r.json()


def uid(c,h):
    return c.app.state.commerce.auth(h["Authorization"][7:])


def test_history_restore_review_reset_and_logout(app_client):
    c=app_client;h=user(c)
    first=chat(c,h,"dosa under 500 within 30 minutes")
    assert first["preview"]["address"] and "confirmation_id" not in first["preview"]
    assert first["preview"]["cart"]==first["cart"] and first["preview"]["expires_at"]>0
    old=c.app.state.commerce.chat_state(uid(c,h))["confirmation_id"]
    restored=c.get("/api/session",headers=h).json()
    assert restored["messages"][-1]["content"]==first["message"] and restored["cart"]==first["cart"]
    assert restored["preview"] is None
    assert c.delete("/api/session",headers=h).json()["messages"]==[]
    with pytest.raises(Problem):c.app.state.commerce.place(uid(c,h),old)
    assert c.get("/api/cart",headers=h).json()==first["cart"]
    assert chat(c,h,"yes")["action"]=="clarify"
    assert chat(c,h,"under 500")["action"]=="preview"
    placed=chat(c,h,"yes")
    orders=c.get("/api/orders",headers=h).json()
    assert orders[0]["order_id"]==placed["order_id"]
    assert c.get("/api/session",headers=h).json()["last_order_id"]==placed["order_id"]
    other=user(c)
    assert c.get("/api/orders",headers=other).json()==[]
    assert c.get("/api/session",headers=other).json()["messages"]==[]
    assert c.post("/api/auth/logout",headers=h).status_code==200
    assert c.get("/api/session",headers=h).status_code==401


def test_restore_does_not_mark_a_removed_dish_as_selected(app_client):
    c=app_client;h=user(c)
    choices=chat(c,h,"show vegetarian choices under 500")["choices"]
    dish=choices[0]
    edit(c,h,mode="choose",dish_id=dish["id"])
    assert c.get("/api/session",headers=h).json()["choice_replace_id"]==dish["id"]
    edit(c,h,mode="remove",dish_id=dish["id"])
    restored=c.get("/api/session",headers=h).json()
    assert not restored["cart"]["items"] and restored["choice_replace_id"] is None
    assert any(d["id"]==dish["id"] for d in restored["choices"])
    assert edit(c,h,mode="choose",dish_id=dish["id"])["action"]=="preview"


def test_reorder_current_prices_profile_and_consent(app_client):
    c=app_client;h=user(c)
    first=chat(c,h,"dosa under 500")
    placed=chat(c,h,"yes")
    commerce=c.app.state.commerce
    dish=first["cart"]["items"][0]["dish"]
    commerce.dishes[dish["id"]]["price"]+=10
    repeated=edit(c,h,mode="reorder",order_id=placed["order_id"])
    assert repeated["action"]=="preview" and repeated["cart"]["total"]==first["cart"]["total"]+10
    assert c.get("/api/orders",headers=h).json()[0]["cart"]["total"]==first["cart"]["total"]
    assert edit(c,h,mode="reorder",order_id=placed["order_id"])["action"]=="blocked"
    edit(c,h,mode="clear")
    commerce.update_profile(uid(c,h),Profile(city="Mumbai",diet="veg"))
    rejected=edit(c,h,mode="reorder",order_id=placed["order_id"])
    assert rejected["action"]=="blocked" and not rejected["cart"]["items"]


def test_numbered_choice_and_missing_reference(app_client):
    c=app_client;h=user(c)
    assert chat(c,h,"the second option")["action"]=="clarify"
    choices=chat(c,h,"show choices under 500")
    selected=chat(c,h,"choose the second option")
    assert selected["action"]=="preview"
    assert selected["cart"]["items"][0]["dish"]["id"]==choices["choices"][1]["id"]


def test_multi_dish_atomic_and_pending_budget(app_client):
    c=app_client;h=user(c)
    impossible=chat(c,h,"two dosas and one rice under 1 without peanuts and dairy")
    assert impossible["action"]=="clarify" and not impossible["cart"]["items"]
    result=chat(c,h,"under 2000")
    assert result["action"]=="preview",result
    assert len(result["cart"]["items"])==2
    assert sorted(i["quantity"] for i in result["cart"]["items"])==[1,2]
    assert result["cart"]["total"]<=2000
    assert all(not set(i["dish"]["allergens"])&{"peanut","dairy"} for i in result["cart"]["items"])


@pytest.mark.parametrize("text",[
    "do dosa 1000 ke andar 30 minute ke andar bina moongfali",
    "दो डोसा 1000 रुपये बिना मूंगफली",
])
def test_hinglish_constraints_and_confirmation(app_client,text):
    c=app_client;h=user(c)
    result=chat(c,h,text)
    assert result["action"]=="preview",result
    assert result["cart"]["total"]<=1000 and result["cart"]["items"][0]["quantity"]==2
    assert all("peanut" not in i["dish"]["allergens"] for i in result["cart"]["items"])
    assert chat(c,h,"haan")["action"]=="placed"


def test_time_suggestions_are_real_time_labeled(app_client):
    assert "breakfast" in time_recommendation(datetime(2026,1,1,8))[1]
    assert "lunch" in time_recommendation(datetime(2026,1,1,12))[1]
    c=app_client;h=user(c)
    result=chat(c,h,"recommend for now")
    assert result["action"]=="choices" and "IST" in result["message"]
    assert not result["cart"]["items"]


def test_direct_cart_and_preview_enforce_saved_policy(app_client):
    c=app_client;h=user(c);commerce=c.app.state.commerce;owner=uid(c,h)
    first=chat(c,h,"dosa under 500")
    old=commerce.chat_state(owner)["confirmation_id"]
    chat(c,h,"within 1 minute")
    with pytest.raises(Problem):commerce.place(owner,old)
    with pytest.raises(Problem):commerce.preview(owner)
    before=commerce.cart(owner)
    dish=before.items[0].dish
    with pytest.raises(Problem):commerce.change_cart(owner,dish.id,99,"set")
    assert commerce.cart(owner)==before
    assert c.post("/api/cart",headers=h,json={"dish_id":dish.id,"quantity":True}).status_code==422


def test_batch_rollback_and_concurrent_single_use(app_client):
    c=app_client;h=user(c);commerce=c.app.state.commerce;owner=uid(c,h)
    safe=commerce.search(owner)[0].matching_dishes[0]
    bad=next(d for d in commerce.dishes.values() if d["veg_type"]=="nonveg")
    with pytest.raises(Problem):commerce.batch_cart(owner,[CartChange(dish_id=safe.id),CartChange(dish_id=bad["id"])])
    assert not commerce.cart(owner).items
    commerce.change_cart(owner,safe.id)
    preview=commerce.preview(owner)
    def place(_):
        try:return commerce.place(owner,preview.confirmation_id).status
        except Problem:return "rejected"
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(place,range(2)))==["placed","rejected"]


def test_group_member_isolation_budget_and_stale_confirmation(app_client):
    c=app_client;host=user(c);member=user(c);stranger=user(c)
    commerce=c.app.state.commerce
    group=c.post("/api/groups",headers=host,json={"name":"Lunch","budget":3000}).json()
    gid=group["id"]
    assert c.get(f"/api/groups/{gid}",headers=stranger).status_code==404
    joined=c.post("/api/groups/join",headers=member,json={"invite_code":group["invite_code"]}).json()
    assert joined["member_count"]==2 and joined["invite_code"] is None
    dish=commerce.search(uid(c,host))[0].matching_dishes[0]
    path=f"/api/groups/{gid}/items"
    assert c.post(path,headers=member,json={"dish_id":dish.id,"quantity":1}).status_code==200
    assert edit(c,member,mode="group",group_id=gid)["action"]=="blocked"
    prepared=edit(c,host,mode="group",group_id=gid)
    assert prepared["action"]=="preview" and prepared["cart"]["total"]==dish.price
    old=commerce.chat_state(uid(c,host))["confirmation_id"]
    # A host cannot edit someone else's contribution by using the same dish ID.
    c.post(path,headers=host,json={"dish_id":dish.id,"quantity":0})
    assert c.get(f"/api/groups/{gid}",headers=member).json()["total"]==dish.price
    c.post(path,headers=member,json={"dish_id":dish.id,"quantity":2})
    with pytest.raises(Problem):commerce.place(uid(c,host),old)
    assert c.post("/api/orders/preview",headers=host).status_code==409
    refreshed=edit(c,host,mode="group",group_id=gid)
    assert refreshed["cart"]["total"]==dish.price*2
    assert chat(c,host,"yes")["action"]=="placed"
    shared=c.get(f"/api/groups/{gid}",headers=member).json()
    assert shared["closed"] and shared["order_status"]=="PLACED" and shared["order_id"]
    assert c.get("/api/orders/"+shared["order_id"],headers=member).status_code==404
    assert c.post(path,headers=member,json={"dish_id":dish.id,"quantity":1}).status_code==400


def test_group_allergens_and_member_profile_change(app_client):
    c=app_client;host=user(c,diet="nonveg");member=user(c,diet="nonveg",allergens=["dairy"])
    commerce=c.app.state.commerce
    group=c.post("/api/groups",headers=host,json={"budget":1000}).json();gid=group["id"]
    c.post("/api/groups/join",headers=member,json={"invite_code":group["invite_code"]})
    available=[d for r in commerce.search(uid(c,host)) for d in r.matching_dishes]
    dairy=next(d for d in available if "dairy" in d.allergens)
    assert c.post(f"/api/groups/{gid}/items",headers=member,json={"dish_id":dairy.id,"quantity":1}).status_code==422
    safe=next(d for d in available if "dairy" not in d.allergens)
    assert c.post(f"/api/groups/{gid}/items",headers=member,json={"dish_id":safe.id,"quantity":1}).status_code==200
    assert edit(c,host,mode="group",group_id=gid)["action"]=="preview"
    commerce.update_profile(uid(c,member),Profile(city="Mumbai",diet="nonveg"))
    assert chat(c,host,"yes")["action"]=="blocked"
    commerce.update_profile(uid(c,member),Profile(city="Bengaluru",diet="nonveg"))
    assert c.post("/api/orders/preview",headers=host).status_code==409
    assert c.get("/api/orders",headers=host).json()==[]


def test_group_budget_rollback_and_clear_checkout(app_client):
    c=app_client;host=user(c);commerce=c.app.state.commerce
    group=c.post("/api/groups",headers=host,json={"budget":500}).json();gid=group["id"]
    dish=commerce.search(uid(c,host),max_price=500)[0].matching_dishes[0]
    path=f"/api/groups/{gid}/items"
    assert c.post(path,headers=host,json={"dish_id":dish.id,"quantity":99}).status_code==422
    assert c.get(f"/api/groups/{gid}",headers=host).json()["total"]==0
    c.post(path,headers=host,json={"dish_id":dish.id,"quantity":1})
    edit(c,host,mode="group",group_id=gid)
    assert edit(c,host,mode="clear")["cart"]["items"]==[]
    assert chat(c,host,"dosa under 500")["action"]=="preview"


def test_menu_filters_and_request_limits(app_client):
    c=app_client;h=user(c)
    hit=c.app.state.commerce.search(uid(c,h))[0]
    menu=c.get(f"/api/restaurants/{hit.id}/menu?max_price=300&min_spice=2&allergens=peanut",headers=h)
    assert menu.status_code==200
    assert all(d["price"]<=300 and d["spice_level"]>=2 and "peanut" not in d["allergens"] for d in menu.json())
    assert c.get("/api/restaurants?min_spice=6",headers=h).status_code==422
    assert c.get("/api/restaurants?veg=maybe",headers=h).status_code==422
    assert c.post("/api/chat",headers=h,content='{"message":"'+"x"*70000+'"}').status_code==413
    for _ in range(21):
        result=c.post("/api/auth/login",json={"email":"bad","password":"wrong"})
    assert result.status_code==429
