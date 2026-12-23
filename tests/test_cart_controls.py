import pytest
from starlette.testclient import TestClient

from app.commerce import Problem
from app.main import create_app


@pytest.fixture
def session(tmp_path):
    with TestClient(create_app(tmp_path / "controls.db", use_llm=False)) as client:
        token = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg", "allergens": ["peanut"]}).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        def chat(message):
            response = client.post("/api/chat", headers=headers, json={"message": message})
            assert response.status_code == 200
            return response.json()
        def edit(dish_id, mode="set", quantity=1):
            response = client.post("/api/cart/edit", headers=headers, json={"dish_id": dish_id, "mode": mode, "quantity": quantity})
            assert response.status_code == 200
            return response.json()
        commerce = client.app.state.commerce
        yield client, headers, chat, edit, commerce, commerce.auth(token)


def test_browse_choices_show_details_without_changing_cart(session):
    _, _, chat, _, _, _ = session
    result = chat("show options for something spicy under 300 within 30 minutes without dairy")
    assert result["action"] == "choices" and not result["cart"]["items"]
    assert 1 <= len(result["choices"]) <= 4
    assert not {"add_to_cart", "preview_order", "place_order"} & {e["name"] for e in result["events"]}
    for dish in result["choices"]:
        assert dish["price"] <= 300 and dish["eta_minutes"] <= 30 and dish["spice_level"] >= 4
        assert not {"peanut", "dairy"} & set(dish["allergens"])
        assert dish["veg_type"] == "veg" and 0 <= dish["rating"] <= 5
        assert "restaurant_name" in dish and "description" not in dish


def test_choose_then_plus_minus_remove_and_fresh_confirmations(session):
    _, _, chat, edit, commerce, uid = session
    options = chat("show vegetarian choices under 2000")
    dish = options["choices"][0]
    chosen = edit(dish["id"], "choose")
    assert chosen["action"] == "preview" and chosen["cart"]["items"][0]["quantity"] == 1
    old = commerce.chat_state(uid)["confirmation_id"]
    increased = edit(dish["id"], quantity=2)
    assert increased["cart"]["total"] == 2 * dish["price"] and increased["action"] == "preview"
    with pytest.raises(Problem):
        commerce.place(uid, old)
    newer = commerce.chat_state(uid)["confirmation_id"]
    assert newer != old
    decreased = edit(dish["id"], quantity=1)
    assert decreased["cart"]["total"] == dish["price"]
    removed = edit(dish["id"], "remove")
    assert removed["action"] == "cart" and removed["cart"]["items"] == []
    assert not commerce.chat_state(uid).get("confirmation_id")
    assert chat("yes")["action"] == "clarify"
    assert all(e["name"] != "place_order" for r in (chosen, increased, decreased, removed) for e in r["events"])


def test_choose_alternative_replaces_suggestion_and_invalidates_preview(session):
    _, _, chat, edit, commerce, uid = session
    first = chat("something spicy under 500 within 30 minutes")
    assert first["action"] == "preview" and len(first["choices"]) > 1
    old = commerce.chat_state(uid)["confirmation_id"]
    alternative = first["choices"][1]
    result = edit(alternative["id"], "choose")
    assert result["action"] == "preview"
    assert len(result["cart"]["items"]) == 1
    assert result["cart"]["items"][0]["dish"]["id"] == alternative["id"]
    assert result["choice_replace_id"] == alternative["id"]
    with pytest.raises(Problem):
        commerce.place(uid, old)


def test_budget_rejected_without_mutation_and_zero_quantity_removes(session):
    _, _, chat, edit, commerce, uid = session
    first = chat("something spicy under 300")
    item = first["cart"]["items"][0]
    result = edit(item["dish"]["id"], quantity=99)
    assert result["action"] == "clarify" and result["cart"] == first["cart"]
    assert not commerce.chat_state(uid).get("confirmation_id")
    assert edit(item["dish"]["id"], quantity=0)["cart"]["items"] == []


def test_edits_respect_new_restrictions_and_allow_cleanup(session):
    _, _, chat, edit, _, _ = session
    first = chat("dosa under 2000")
    dish = first["cart"]["items"][0]["dish"]
    chat("within 1 minute")
    blocked = edit(dish["id"], quantity=2)
    assert blocked["action"] == "clarify" and blocked["cart"] == first["cart"]
    assert edit(dish["id"], "remove")["cart"]["items"] == []


def test_unoffered_choice_and_cross_user_edit_cannot_change_cart(session):
    client, _, chat, edit, commerce, uid = session
    first = chat("something spicy under 500")
    before = commerce.cart(uid)
    assert edit("not-offered", "choose")["action"] == "blocked"
    assert commerce.cart(uid) == before
    other = client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"}).json()["token"]
    response = client.post("/api/cart/edit", headers={"Authorization": "Bearer " + other}, json={"dish_id": first["choices"][0]["id"], "mode": "choose"})
    assert response.json()["action"] == "blocked" and not response.json()["cart"]["items"]
    assert commerce.cart(uid) == before


@pytest.mark.parametrize("quantity", [-1, 100, True, 1.5, "2"])
def test_edit_validation(session, quantity):
    client, headers, _, _, _, _ = session
    assert client.post("/api/cart/edit", headers=headers, json={"dish_id": "D0001", "mode": "set", "quantity": quantity}).status_code == 422
    assert client.post("/api/cart/edit", json={"dish_id": "D0001", "mode": "set"}).status_code == 401


def test_replacement_failure_rolls_back_cart_and_preview(session):
    _, _, _, _, commerce, uid = session
    safe = commerce.search(uid)[0].matching_dishes[0]
    commerce.change_cart(uid, safe.id)
    before = commerce.cart(uid)
    preview = commerce.preview(uid)
    unsafe = next(d for d in commerce.dishes.values() if d["veg_type"] == "nonveg")
    with pytest.raises(Problem):
        commerce.change_cart(uid, unsafe["id"], 1, "set", replace_dish_id=safe.id)
    assert commerce.cart(uid) == before
    assert commerce.place(uid, preview.confirmation_id).status == "placed"


def test_stale_profile_choice_is_revalidated(session):
    _, _, chat, edit, commerce, uid = session
    result = chat("show vegetarian options under 500")
    selected = result["choices"][0]
    from app.commerce import Profile
    commerce.update_profile(uid, Profile(city="Mumbai", diet="veg"))
    rejected = edit(selected["id"], "choose")
    assert rejected["action"] == "blocked" and rejected["cart"]["items"] == []


def test_generic_browse_uses_saved_profile(session):
    _, _, chat, _, _, _ = session
    result = chat("show dish choices")
    assert result["action"] == "choices" and result["choices"]
    assert not result["cart"]["items"]


def test_ui_edit_high_value_order_still_needs_two_confirmations(session):
    _, _, chat, edit, _, _ = session
    first = chat("dosa under 10000")
    dish = first["cart"]["items"][0]["dish"]
    large = edit(dish["id"], quantity=2000 // dish["price"] + 1)
    assert large["action"] == "preview" and large["cart"]["total"] > 2000
    assert chat("yes")["action"] == "extra_confirmation"
    assert chat("yes")["action"] == "placed"


def test_choose_preserves_existing_portions_of_another_cart_item(session):
    _, _, chat, edit, commerce, uid = session
    first = chat("show vegetarian choices under 10000")
    a, b = first["choices"][:2]
    edit(a["id"], "choose")
    commerce.change_cart(uid, b["id"], quantity=2)
    selected = edit(b["id"], "choose")
    assert selected["action"] == "preview"
    assert len(selected["cart"]["items"]) == 1
    assert selected["cart"]["items"][0]["quantity"] == 3
