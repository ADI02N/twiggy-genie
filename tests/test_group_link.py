"""Two-account end-to-end test for shareable group invite codes (?join=CODE)."""
from starlette.testclient import TestClient

from app.main import create_app


def test_group_invite_flow_two_accounts_same_city_and_isolation(tmp_path):
    with TestClient(create_app(tmp_path / "group_link.db", use_llm=False)) as c:
        host_token = c.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500},
        ).json()["token"]
        friend_token = c.post(
            "/api/eval/token",
            json={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 500},
        ).json()["token"]
        outsider_token = c.post(
            "/api/eval/token",
            json={"city": "Mumbai", "diet": "veg", "allergens": [], "budget": 500},
        ).json()["token"]

        hh = {"Authorization": "Bearer " + host_token}
        fh = {"Authorization": "Bearer " + friend_token}
        oh = {"Authorization": "Bearer " + outsider_token}

        group = c.post("/api/groups", headers=hh, json={"name": "Friday Meal", "budget": 1000}).json()
        code = group["invite_code"]
        assert code

        # Different city user must be rejected.
        assert c.post("/api/groups/join", headers=oh, json={"invite_code": code}).status_code == 400

        # Same-city friend joins via the invite code.
        joined = c.post("/api/groups/join", headers=fh, json={"invite_code": code})
        assert joined.status_code == 200
        gid = joined.json()["id"]
        assert gid == group["id"] and joined.json()["member_count"] == 2
        assert joined.json()["is_host"] is False and joined.json()["invite_code"] is None

        # Friend adds their own eligible dish; host can see it in the group draft.
        dish = c.get("/api/discovery", headers=fh).json()["dishes"][0]
        added = c.post(f"/api/groups/{gid}/items", headers=fh, json={"dish_id": dish["id"], "quantity": 1})
        assert added.status_code == 200 and added.json()["total"] == dish["price"]

        host_view = c.get(f"/api/groups/{gid}", headers=hh).json()
        assert host_view["member_count"] == 2 and host_view["total"] == dish["price"]
        assert host_view["items"][0]["mine"] is False
