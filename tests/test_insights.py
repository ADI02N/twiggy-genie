import json
import sqlite3

import pytest
from starlette.testclient import TestClient

from app import insights
from app.commerce import Profile
from app.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/"insights.db",use_llm=False)) as c:
        yield c


def user(client,**extra):
    token=client.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","budget":500,"allergens":["peanut"],**extra}).json()["token"]
    return {"Authorization":"Bearer "+token}


def test_live_constraints_survive_followups_restore_and_reset(client):
    h=user(client)
    first=client.post("/api/chat",headers=h,json={"message":"show spicy choices under 300 within 30 minutes"}).json()
    policy=first["constraints"]
    assert policy["saved"]["budget"]==500
    assert policy["current"]["max_total"]==300 and policy["current"]["max_eta"]==30
    assert policy["current"]["excluded"]==["peanut"]
    assert first["recommendation_reasons"] and set(first["recommendation_reasons"])=={d["id"] for d in first["choices"]}
    follow=client.post("/api/chat",headers=h,json={"message":"under 200"}).json()
    assert follow["constraints"]["current"]["max_total"]==200
    assert follow["constraints"]["current"]["max_eta"]==30
    assert client.get("/api/session",headers=h).json()["constraints"]==follow["constraints"]
    reset=client.delete("/api/session",headers=h).json()["constraints"]
    assert not reset["has_request"] and "max_total" not in reset["current"]
    assert reset["current"]["excluded"]==["peanut"] and reset["saved"]["budget"]==500
    assert "address" not in policy["saved"]


def test_reasons_account_for_replacement_quantities_and_other_cart_items():
    profile=Profile(city="Pune",diet="veg",allergens=["peanut"],budget=500)
    a={"id":"a","price":150,"eta_minutes":20,"veg_type":"veg","jain_friendly":False,"allergens":[],"spice_level":4}
    b={**a,"id":"b","price":50}
    c={**a,"id":"c","price":120,"eta_minutes":45,"allergens":["peanut"]}
    cart={"items":[{"dish":a,"quantity":2,"subtotal":300},{"dish":b,"quantity":1,"subtotal":50}],"total":350}
    state={"choice_replace_id":"a","max_total":300,"max_eta":30,"diet":"veg","min_spice":4}
    reasons=insights.recommendation_reasons(profile,state,cart,[a,b,c])
    assert any("₹350" in r and "exceeds" in r for r in reasons["a"])
    assert any("₹150" in r and "fits" in r for r in reasons["b"])
    assert any("₹290" in r and "fits" in r for r in reasons["c"])
    assert any("Contains excluded allergens: peanut" in r for r in reasons["c"])
    assert any("exceeds your 30-minute" in r for r in reasons["c"])
    assert not any("No listed" in r for r in reasons["c"])


def test_panel_and_explanations_honor_a_stricter_saved_profile():
    profile=Profile(city="Pune",diet="veg",allergens=["peanut"])
    state={"diet":"nonveg","excluded":["dairy"]}
    snapshot=insights.constraints(profile,state)
    assert snapshot["current"]["diet"]=="veg"
    assert snapshot["current"]["excluded"]==["dairy","peanut"]
    dish={"id":"chicken","price":100,"eta_minutes":20,"veg_type":"nonveg","jain_friendly":False,"allergens":[],"spice_level":3}
    reasons=insights.recommendation_reasons(profile,state,{"items":[],"total":0},[dish])["chicken"]
    assert any("Does not meet your current diet" in line for line in reasons)


def test_dashboard_requires_auth_and_only_contains_owned_activity(client):
    assert client.get("/api/dashboard").status_code==401
    a=user(client,address="PRIVATE-ADDRESS-MARKER" )
    b=user(client)
    client.post("/api/chat",headers=a,json={"message":"show vegetarian choices under 300"})
    response=client.get("/api/dashboard",headers=a)
    assert response.status_code==200 and response.headers["cache-control"]=="no-store"
    activity=response.json()["activity"]
    assert activity["count"]==1 and activity["tools"] and activity["mean_latency_ms"]>0
    assert "PRIVATE-ADDRESS-MARKER" not in response.text
    assert a["Authorization"] not in response.text
    assert client.get("/api/dashboard",headers=b).json()["activity"]["count"]==0


def test_activity_traces_remove_secrets_and_count_partial_model_usage(client):
    h=user(client);commerce=client.app.state.commerce;uid=commerce.auth(h["Authorization"][7:])
    secret="gsk_TEST_SECRET_ADDRESS"
    events=[{"type":"tool","name":"add_to_cart","success":False,"duration_ms":4,"summary":secret,
             "arguments":{"token":secret,"confirmation_id":secret,"query":secret,"address":secret,"quantity":2}},
            {"type":"model","name":"fallback_parser","success":False,"attempted":True,"duration_ms":10,"reason":"http_429","usage":{"prompt_tokens":20}},
            {"type":"model","name":secret,"success":False,"attempted":False,"reason":secret}]
    insights.record_turn(commerce,uid,"blocked",25,events)
    data=client.get("/api/dashboard",headers=h).json()["activity"]
    assert secret not in json.dumps(data)
    assert data["safety_stops"]==1 and data["model_attempts"]==1 and data["fallbacks"]==2
    assert data["input_tokens"]==20 and not data["usage_complete"]
    assert data["turns"][0]["events"][0]["arguments"]=={"quantity":2}


def test_activity_is_bounded_persistent_and_does_not_store_messages(client):
    h=user(client);commerce=client.app.state.commerce;uid=commerce.auth(h["Authorization"][7:])
    for i in range(55):insights.record_turn(commerce,uid,"clarify",i,[])
    data=insights.activity(commerce,uid)
    assert data["count"]==50 and data["clarifications"]==50
    assert data["turns"][-1]["latency_ms"]==5
    with TestClient(create_app(commerce.path,use_llm=False)) as restored:
        assert restored.get("/api/dashboard",headers=h).json()["activity"]["count"]==50


def test_activity_write_failure_does_not_fail_a_completed_turn(client,monkeypatch):
    commerce=client.app.state.commerce
    def broken(*args,**kwargs):raise sqlite3.OperationalError("database unavailable")
    monkeypatch.setattr(commerce,"db",broken)
    insights.record_turn(commerce,"test-user","placed",10,[])


def test_evaluation_snapshot_is_projected_and_missing_or_corrupt_is_unavailable(tmp_path,monkeypatch):
    path=tmp_path/"report.json";monkeypatch.setattr(insights,"REPORT",path)
    assert insights.evaluation_report()=={"available":False}
    path.write_text("not json",encoding="utf8")
    assert insights.evaluation_report()=={"available":False}
    samples=json.loads((insights.ROOT/"data/intents.json").read_text(encoding="utf8"))
    secret="PRIVATE-REPORT-TOKEN"
    rows=[{"id":c["id"],"text":secret,"success":True,"failures":[],"violations":[],"latency_ms":10,"events":[],"token":secret} for c in samples]
    path.write_text(json.dumps({"generated_at":123,"summary":{},"cases":rows}),encoding="utf8")
    data=insights.evaluation_report()
    assert data["available"] and data["passed"]==40 and data["generated_at"]==123
    assert secret not in json.dumps(data)
    rows[0]["id"]=rows[1]["id"]
    path.write_text(json.dumps({"cases":rows}),encoding="utf8")
    assert not insights.evaluation_report()["available"]
