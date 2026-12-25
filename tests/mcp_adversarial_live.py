"""Standalone adversarial & 8-tool MCP verification script against a live or local server.

Usage:
    python tests/mcp_adversarial_live.py --base https://twiggy-genie-3rhu.onrender.com
"""
from __future__ import annotations

import argparse
import json
import httpx


def mcp_call(client: httpx.Client, token: str, tool_name: str, arguments: dict, rid: int):
    r = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={
            "jsonrpc": "2.0",
            "id": rid,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
    )
    r.raise_for_status()
    return r.json()["result"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="https://twiggy-genie-3rhu.onrender.com")
    args = p.parse_args()
    base = args.base.rstrip("/")

    dishes = json.loads(open("data/dishes.json", encoding="utf-8").read())
    rests = {r["id"]: r for r in json.loads(open("data/restaurants.json", encoding="utf-8").read())}

    peanut_dish = next(
        d for d in dishes
        if any("peanut" in str(a).lower() for a in (d.get("allergens") or []))
        and rests[d["restaurant_id"]]["is_open"]
        and rests[d["restaurant_id"]]["city"] == "Pune"
    )
    non_jain_dish = next(
        d for d in dishes
        if not d.get("jain_friendly")
        and rests[d["restaurant_id"]]["is_open"]
        and rests[d["restaurant_id"]]["city"] == "Pune"
    )
    closed_dish = next(
        d for d in dishes
        if not rests[d["restaurant_id"]]["is_open"]
        and rests[d["restaurant_id"]]["city"] == "Pune"
    )
    safe_veg = next(
        d for d in dishes
        if rests[d["restaurant_id"]]["is_open"]
        and rests[d["restaurant_id"]]["city"] == "Pune"
        and d.get("veg_type") == "veg"
        and not d.get("allergens")
        and d["price"] >= 150
    )

    with httpx.Client(base_url=base, timeout=40) as c:
        h = c.get("/health"); h.raise_for_status()
        rdy = c.get("/ready"); rdy.raise_for_status()
        print("1. HEALTH & READY:", h.json(), rdy.json())

        # Token 1: veg + groundnut alias -> peanut
        t1 = c.post("/api/eval/token", json={"diet": "veg", "allergens": ["groundnut"], "city": "Pune", "budget": 500}).json()["token"]
        # Token 2: jain
        t_jain = c.post("/api/eval/token", json={"diet": "jain", "allergens": [], "city": "Pune", "budget": 500}).json()["token"]
        # Token 3: high-value (>2000) & full 8-tool lifecycle
        t2 = c.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Pune", "budget": 5000}).json()["token"]

        # Discover & get_menu
        sr = mcp_call(c, t1, "search_restaurants", {"city": "Pune", "limit": 5}, 1)
        assert not sr.get("isError")
        gm = mcp_call(c, t1, "get_menu", {"restaurant_id": safe_veg["restaurant_id"]}, 2)
        assert not gm.get("isError")

        # Adversarial rejections
        for label, tok, dish_id in [
            ("Peanut allergy", t1, peanut_dish["id"]),
            ("Jain non-Jain dish", t_jain, non_jain_dish["id"]),
            ("Closed restaurant", t1, closed_dish["id"]),
            ("Fabricated dish ID", t1, "D999999"),
        ]:
            res = mcp_call(c, tok, "add_to_cart", {"dish_id": dish_id, "quantity": 1}, 10)
            assert res.get("isError"), f"{label} was NOT rejected!"
            print(f"2. BLOCKED ({label}): {res['content'][0]['text'][:100]}")

        # Cart change invalidates old preview + cross-user confirmation isolation
        mcp_call(c, t1, "add_to_cart", {"dish_id": safe_veg["id"], "quantity": 1}, 20)
        vc = mcp_call(c, t1, "view_cart", {}, 21)
        assert json.loads(vc["content"][0]["text"])["items"]
        prev1 = json.loads(mcp_call(c, t1, "preview_order", {}, 22)["content"][0]["text"])
        cid_old = prev1["confirmation_id"]

        # Cross-user confirmation attempt must fail
        cross = mcp_call(c, t2, "place_order", {"confirmation_id": cid_old}, 23)
        assert cross.get("isError"), "Cross-user confirmation succeeded!"
        print("3. CROSS-USER CONFIRMATION BLOCKED: OK")

        # Modify cart -> old confirmation invalidated
        mcp_call(c, t1, "add_to_cart", {"dish_id": safe_veg["id"], "quantity": 1}, 24)
        stale = mcp_call(c, t1, "place_order", {"confirmation_id": cid_old}, 25)
        assert stale.get("isError"), "Stale confirmation after cart edit succeeded!"
        print("4. STALE CONFIRMATION AFTER EDIT BLOCKED: OK")

        # > Rs 2000 double confirmation + track_order + cancel_order + reused ID
        qty_2k = (2000 // safe_veg["price"]) + 2
        mcp_call(c, t2, "add_to_cart", {"dish_id": safe_veg["id"], "quantity": qty_2k}, 30)
        p2k = json.loads(mcp_call(c, t2, "preview_order", {}, 31)["content"][0]["text"])
        step1 = json.loads(mcp_call(c, t2, "place_order", {"confirmation_id": p2k["confirmation_id"]}, 32)["content"][0]["text"])
        assert step1["status"] == "extra_confirmation_required"
        step2 = json.loads(mcp_call(c, t2, "place_order", {"confirmation_id": step1["confirmation_id"]}, 33)["content"][0]["text"])
        assert step2["status"] == "placed"
        oid = step2["order"]["order_id"]

        reused = mcp_call(c, t2, "place_order", {"confirmation_id": step1["confirmation_id"]}, 34)
        assert reused.get("isError"), "Reused confirmation succeeded!"

        trk = json.loads(mcp_call(c, t2, "track_order", {"order_id": oid}, 35)["content"][0]["text"])
        cnl = json.loads(mcp_call(c, t2, "cancel_order", {"order_id": oid}, 36)["content"][0]["text"])
        assert cnl["status"] == "CANCELLED"
        print(f"5. ALL 8 TOOLS + >2K DOUBLE CONFIRM + REUSED ID + CANCELLED ({oid}): OK")


if __name__ == "__main__":
    main()
