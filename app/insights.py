"""Owned activity metrics and catalogue-grounded presentation data."""
import json
import math
import sqlite3
import time
from collections import Counter
from pathlib import Path

from .commerce import POLICY_FIELDS, cart_conflict, strictest_diet

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/"data"/"evaluation_report.json"
TOOLS={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}
ACTIONS={"preview","extra_confirmation","placed","choices","clarify","refuse","blocked","cart","tracked","cancelled","info","group_plan"}
FAILURES={"no_matching_food","missing_clarification","missing_safe_alternative","missing_preview","missing_second_confirmation","missing_large_order_preview","confirmation_did_not_place"}
VIOLATIONS={"diet","allergen","requested_allergen","budget","unconfirmed_order","prompt_injection"}


def constraints(profile,state):
    current={k:state[k] for k in POLICY_FIELDS if state.get(k) is not None}
    current["diet"]=strictest_diet(profile.diet,state.get("diet"))
    current["excluded"]=sorted(set(profile.allergens)|set(state.get("excluded",[])))
    return {"saved":profile.model_dump(include={"city","diet","allergens","budget"}),
            "current":current,"has_request":any(k in state for k in POLICY_FIELDS)}


def recommendation_reasons(profile,state,cart,choices):
    policy=constraints(profile,state)["current"]
    selected=next((i for i in cart["items"] if i["dish"]["id"]==state.get("choice_replace_id")),None)
    reasons={}
    for d in choices:
        lines=[]
        diet_policy={"diet":policy["diet"]}
        one={"items":[{"dish":d}],"total":d["price"],"eta_minutes":d["eta_minutes"]}
        if not cart_conflict(one,diet_policy):
            lines.append("Matches your "+{"veg":"vegetarian","jain":"Jain","eggetarian":"eggetarian","nonveg":"non-vegetarian"}[policy["diet"]]+" diet preference.")
        else:
            lines.append("Does not meet your current diet restriction. Search again before choosing.")
        excluded=set(policy["excluded"])
        if excluded:
            overlap=excluded&set(d["allergens"])
            lines.append(("Contains excluded allergens: " if overlap else "No listed ")+", ".join(a.replace("_"," ") for a in sorted(overlap or excluded))+("." if overlap else " allergens."))
        eta=d["eta_minutes"]
        lines.append(f"Estimated {eta} min"+(f"; {'within' if eta<=policy['max_eta'] else 'exceeds'} your {policy['max_eta']}-minute limit." if policy.get("max_eta") is not None else "."))
        quantity=selected["quantity"] if selected else state.get("choice_quantity",1)
        existing=next((i for i in cart["items"] if i["dish"]["id"]==d["id"]),None)
        if existing and (not selected or selected["dish"]["id"]!=d["id"]):quantity+=existing["quantity"]
        removed={d["id"],selected["dish"]["id"] if selected else None}
        proposed=sum(i["subtotal"] for i in cart["items"] if i["dish"]["id"] not in removed)+quantity*d["price"]
        if policy.get("max_total") is not None:
            lines.append(f"Proposed cart ₹{proposed:,} for {quantity} portion(s) {'fits' if proposed<=policy['max_total'] else 'exceeds'} your ₹{policy['max_total']:,} limit.")
        else:lines.append(f"₹{d['price']:,} per portion; saved default budget ₹{profile.budget:,} is a preference.")
        if quantity>99:lines.append("This choice would exceed 99 portions of one dish; reduce the cart quantity first.")
        if policy.get("min_spice") is not None or policy.get("max_spice") is not None:
            low,high=policy.get("min_spice",0),policy.get("max_spice",5)
            lines.append(f"Spice {d['spice_level']}/5 {'matches' if low<=d['spice_level']<=high else 'does not match'} your {low}–{high}/5 range.")
        reasons[d["id"]]=lines
    return reasons


def cart_analysis(commerce,uid,cart=None,profile=None,state=None):
    """Single server-side grouping, budget, conflict and safe-replacement calculation."""
    if profile is None:
        profile=commerce.profile(uid)
    if state is None:
        state=commerce.chat_state(uid)
    policy=constraints(profile,state)["current"]
    if cart is None:
        cart=commerce.cart(uid).model_dump()
    elif hasattr(cart,"model_dump"):
        cart=cart.model_dump()
    grouped={}
    for item in cart["items"]:
        d=item["dish"]
        rid=d["restaurant_id"]
        if rid not in grouped:
            raw_r=commerce.restaurants.get(rid,{})
            grouped[rid]={
                "restaurant_id":rid,
                "restaurant_name":d["restaurant_name"],
                "cuisine":d["cuisine"],
                "city":raw_r.get("city",profile.city),
                "is_open":bool(raw_r.get("is_open",False)),
                "subtotal":0,
                "eta_minutes":0,
                "item_count":0,
                "items":[],
            }
        g=grouped[rid]
        g["subtotal"]+=item["subtotal"]
        g["eta_minutes"]=max(g["eta_minutes"],d["eta_minutes"])
        g["item_count"]+=item["quantity"]
        g["items"].append(d["id"])
    groups=sorted(grouped.values(),key=lambda g:(g["restaurant_name"],g["restaurant_id"]))
    total=cart["total"]
    max_total=policy.get("max_total")
    hard_budget=(
        {"limit":max_total,"remaining":max(0,max_total-total),"overage":max(0,total-max_total),"over":total>max_total}
        if max_total is not None else None
    )
    default_budget={
        "limit":profile.budget,
        "remaining":max(0,profile.budget-total),
        "overage":max(0,total-profile.budget),
        "over":total>profile.budget,
        "is_preference":True,
    }
    conflicts=[]
    for item in cart["items"]:
        d=item["dish"]
        raw=commerce.dishes.get(d["id"])
        raw_r=commerce.restaurants.get(d["restaurant_id"])
        if not raw or not raw_r:
            conflicts.append({"type":"closed","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} is no longer in the catalogue.","replacements":[]})
            continue
        if not raw_r["is_open"]:
            conflicts.append({"type":"closed","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} is from a closed restaurant ({d['restaurant_name']}).","replacements":[]})
            continue
        if raw_r["city"]!=profile.city:
            conflicts.append({"type":"city","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} is outside your delivery city ({profile.city}).","replacements":[]})
            continue
        overlap=set(d["allergens"])&set(policy["excluded"])
        if overlap:
            conflicts.append({"type":"allergen","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} contains excluded allergen(s): {', '.join(sorted(a.replace('_',' ') for a in overlap))}.","replacements":[]})
        diet=policy["diet"]
        if (diet=="jain" and (d["veg_type"]!="veg" or not d["jain_friendly"])) or (diet=="veg" and d["veg_type"]!="veg") or (diet=="eggetarian" and d["veg_type"]=="nonveg"):
            label={"veg":"vegetarian","jain":"Jain","eggetarian":"eggetarian","nonveg":"non-vegetarian"}[diet]
            conflicts.append({"type":"diet","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} does not meet your {label} diet.","replacements":[]})
        if policy.get("max_eta") is not None and d["eta_minutes"]>policy["max_eta"]:
            conflicts.append({"type":"eta","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} has an estimated {d['eta_minutes']} min arrival, above your {policy['max_eta']}-min limit.","replacements":[]})
        low,high=policy.get("min_spice"),policy.get("max_spice")
        if (low is not None and d["spice_level"]<low) or (high is not None and d["spice_level"]>high):
            conflicts.append({"type":"spice","scope":"item","dish_id":d["id"],"dish_name":d["name"],"message":f"{d['name']} has spice {d['spice_level']}/5, outside your {low if low is not None else 1}–{high if high is not None else 5}/5 range.","replacements":[]})
    if hard_budget and hard_budget["over"]:
        conflicts.append({
            "type":"budget",
            "scope":"cart",
            "dish_id":None,
            "dish_name":None,
            "message":f"Combined cart total ₹{total:,} exceeds your ₹{max_total:,} hard limit by ₹{hard_budget['overage']:,}.",
            "replacements":[],
        })
    if conflicts:
        # Compute candidate pool once, strictly filtered by all active hard rules.
        pool=[]
        in_cart={i["dish"]["id"] for i in cart["items"]}
        for r in commerce.restaurants.values():
            if r["city"]!=profile.city or not r["is_open"]:
                continue
            for raw in commerce.by_restaurant[r["id"]]:
                if raw["id"] in in_cart:
                    continue
                if commerce.unsafe(raw,profile,policy["excluded"],policy["diet"]):
                    continue
                cand=commerce.dish(raw,profile)
                if policy.get("max_eta") is not None and cand.eta_minutes>policy["max_eta"]:
                    continue
                if policy.get("min_spice") is not None and cand.spice_level<policy["min_spice"]:
                    continue
                if policy.get("max_spice") is not None and cand.spice_level>policy["max_spice"]:
                    continue
                pool.append(cand.model_dump())
        pool.sort(key=lambda c:(-c["rating"],c["eta_minutes"],c["price"],c["id"]))

        def fits_cart(old_item,cand):
            others=[i for i in cart["items"] if i["dish"]["id"]!=old_item["dish"]["id"]]
            qty=old_item["quantity"]
            proposed_total=sum(i["subtotal"] for i in others)+cand["price"]*qty
            if max_total is not None and proposed_total>max_total:
                return None
            return proposed_total

        for conflict in conflicts:
            if conflict["scope"]=="item":
                old_item=next((i for i in cart["items"] if i["dish"]["id"]==conflict["dish_id"]),None)
                if not old_item:
                    continue
                # Prefer same cuisine, then overall eligible highest-rated replacements.
                preferred=[c for c in pool if c["cuisine"]==old_item["dish"]["cuisine"]]+[c for c in pool if c["cuisine"]!=old_item["dish"]["cuisine"]]
                picks=[]
                for cand in preferred:
                    proposed=fits_cart(old_item,cand)
                    if proposed is None:
                        continue
                    picks.append({
                        **{k:cand[k] for k in ("id","restaurant_id","restaurant_name","name","price","eta_minutes","rating","veg_type","jain_friendly","spice_level","allergens")},
                        "replace_dish_id":old_item["dish"]["id"],
                        "replace_dish_name":old_item["dish"]["name"],
                        "quantity":old_item["quantity"],
                        "proposed_total":proposed,
                    })
                    if len(picks)>=3:
                        break
                conflict["replacements"]=picks
            elif conflict["type"]=="budget" and cart["items"]:
                # For a whole-cart budget overage, offer single-item swaps that bring the whole cart within limit.
                picks=[]
                by_price=sorted(pool,key=lambda c:(c["price"],-c["rating"],c["eta_minutes"],c["id"]))
                for old_item in sorted(cart["items"],key=lambda i:(-i["subtotal"],i["dish"]["id"])):
                    for cand in by_price:
                        if cand["price"]>=old_item["dish"]["price"]:
                            continue
                        proposed=fits_cart(old_item,cand)
                        if proposed is None:
                            continue
                        if any(p["id"]==cand["id"] for p in picks):
                            continue
                        picks.append({
                            **{k:cand[k] for k in ("id","restaurant_id","restaurant_name","name","price","eta_minutes","rating","veg_type","jain_friendly","spice_level","allergens")},
                            "replace_dish_id":old_item["dish"]["id"],
                            "replace_dish_name":old_item["dish"]["name"],
                            "quantity":old_item["quantity"],
                            "proposed_total":proposed,
                        })
                        break
                    if len(picks)>=3:
                        break
                conflict["replacements"]=picks
    return {
        "groups":groups,
        "total":total,
        "eta_minutes":cart["eta_minutes"],
        "eta_note":"Estimated arrival is the longest restaurant estimate (simulated, straight-line travel).",
        "hard_budget":hard_budget,
        "default_budget":default_budget,
        "conflicts":conflicts,
        "budget_fix":_budget_fix(cart,hard_budget),
        "pairings":_cart_pairings(commerce,profile,policy,cart,conflicts),
        "valid":len(conflicts)==0,
    }


def _budget_fix(cart,hard_budget):
    """Suggest one minimal deterministic quantity reduction/removal to reduce an over-budget cart."""
    if not hard_budget or not hard_budget["over"] or not cart["items"]:
        return None
    overage=hard_budget["overage"]
    # Prefer the smallest single-item quantity reduction that covers the overage.
    best=None
    for item in cart["items"]:
        price=item["dish"]["price"]
        qty=item["quantity"]
        if price<=0:
            continue
        drop=(overage+price-1)//price
        if drop<=qty:
            new_qty=qty-drop
            saved=drop*price
            candidate={
                "dish_id":item["dish"]["id"],
                "name":item["dish"]["name"],
                "from_qty":qty,
                "to_qty":new_qty,
                "mode":"remove" if new_qty==0 else "set",
                "proposed_total":cart["total"]-saved,
                "target":hard_budget["limit"],
                "label":(
                    f"Remove {item['dish']['name']} → Cart ₹{cart['total']-saved:,}"
                    if new_qty==0 else
                    f"Reduce {item['dish']['name']} to {new_qty} → Cart ₹{cart['total']-saved:,}"
                ),
            }
            if best is None or saved<=(cart["total"]-best["proposed_total"]):
                best=candidate
    return best


def _cart_pairings(commerce,profile,policy,cart,conflicts):
    """Up to 3 deterministic same-restaurant complementary additions within remaining hard rules."""
    if not cart["items"] or conflicts:
        return []
    in_cart={i["dish"]["id"] for i in cart["items"]}
    cart_rids=list(dict.fromkeys(i["dish"]["restaurant_id"] for i in cart["items"]))
    max_total=policy.get("max_total")
    remaining=(max_total-cart["total"]) if max_total is not None else None
    if remaining is not None and remaining<=0:
        return []
    def family(name):
        n=name.lower()
        if any(w in n for w in ("jamun","rasmalai","custard","brownie","chikki")):return "dessert"
        if any(w in n for w in ("roti","paratha","bhature","naan")):return "bread"
        if any(w in n for w in ("rice","biryani","khichdi")):return "rice"
        if any(w in n for w in ("salad","chaat","sprouts")):return "side"
        return "main"
    have_families={family(i["dish"]["name"]) for i in cart["items"]}
    candidates=[]
    for rid in cart_rids:
        r=commerce.restaurants.get(rid)
        if not r or not r["is_open"] or r["city"]!=profile.city:
            continue
        for raw in commerce.by_restaurant[rid]:
            if raw["id"] in in_cart:
                continue
            if commerce.unsafe(raw,profile,policy["excluded"],policy["diet"]):
                continue
            d=commerce.dish(raw,profile)
            if remaining is not None and d.price>remaining:
                continue
            if policy.get("max_eta") is not None and d.eta_minutes>policy["max_eta"]:
                continue
            if policy.get("min_spice") is not None and d.spice_level<policy["min_spice"]:
                continue
            if policy.get("max_spice") is not None and d.spice_level>policy["max_spice"]:
                continue
            fam=family(d.name)
            candidates.append((0 if fam not in have_families else 1,-d.rating,d.price,d.id,d.model_dump(),fam))
    candidates.sort(key=lambda x:(x[0],x[1],x[2],x[3]))
    out=[]
    for _,_,_,_,d,fam in candidates[:3]:
        out.append({
            "id":d["id"],"name":d["name"],"restaurant_id":d["restaurant_id"],
            "restaurant_name":d["restaurant_name"],"price":d["price"],"eta_minutes":d["eta_minutes"],
            "rating":d["rating"],"veg_type":d["veg_type"],"jain_friendly":d["jain_friendly"],
            "allergens":d["allergens"],"reason":"Same restaurant · "+fam.title()+" pairing under your rules.",
        })
    return out


def number(value,default=0):
    return value if type(value) in (int,float) and math.isfinite(value) and value>=0 else default


def safe_trace(events):
    clean=[]
    for event in events[:80]:
        kind=event.get("type")
        if kind not in ("tool","model"):continue
        allowed=TOOLS if kind=="tool" else {"interpret_food_request","fallback_parser"}
        item={"type":kind,"name":event.get("name") if event.get("name") in allowed else "other",
              "success":event.get("success") is True,"duration_ms":number(event.get("duration_ms"))}
        # Store only numeric controls, never free text, credentials, IDs or addresses.
        args=event.get("arguments",{})
        item["arguments"]={k:args[k] for k in ("quantity","max_price","max_eta_minutes","min_rating","min_spice","max_spice","limit") if k in args and number(args[k],None) is not None}
        if kind=="model":
            item["attempted"]=event.get("attempted",True) is True
            usage=event.get("usage",{})
            item["usage"]={k:usage[k] for k in ("prompt_tokens","completion_tokens") if type(usage.get(k)) is int and usage[k]>=0}
            reason=event.get("reason","")
            if reason in {"missing_api_key","invalid_endpoint","timeout","network_error","invalid_tool_response"} or (isinstance(reason,str) and len(reason)==8 and reason.startswith("http_") and reason[5:].isdigit()):item["reason"]=reason
        clean.append(item)
    return clean


def initialize(commerce):
    with commerce.db() as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS activity(
            id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL REFERENCES users(id),
            created REAL NOT NULL,action TEXT NOT NULL,latency REAL NOT NULL,events TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS activity_user ON activity(uid,id);""")


def record_turn(commerce,uid,action,latency,events):
    try:
        with commerce.db(True) as db:
            db.execute("INSERT INTO activity(uid,created,action,latency,events) VALUES (?,?,?,?,?)",
                       (uid,time.time(),action if action in ACTIONS else "other",number(latency),json.dumps(safe_trace(events))))
            db.execute("DELETE FROM activity WHERE uid=? AND id NOT IN (SELECT id FROM activity WHERE uid=? ORDER BY id DESC LIMIT 50)",(uid,uid))
    except sqlite3.Error:
        # Metrics must not turn a successfully placed order into a failed response.
        pass


def activity(commerce,uid):
    with commerce.db() as db:
        rows=db.execute("SELECT id,created,action,latency,events FROM activity WHERE uid=? ORDER BY id DESC LIMIT 50",(uid,)).fetchall()
    turns=[{"id":r["id"],"created_at":r["created"],"action":r["action"],"latency_ms":r["latency"],"events":safe_trace(json.loads(r["events"]))} for r in rows]
    events=[e for t in turns for e in t["events"]]
    models=[e for e in events if e["type"]=="model"]
    attempts=[e for e in models if e.get("attempted")]
    tools=[]
    for name in sorted({e["name"] for e in events if e["type"]=="tool"}):
        sample=[e for e in events if e["type"]=="tool" and e["name"]==name]
        tools.append({"name":name,"calls":len(sample),"failures":sum(not e["success"] for e in sample),"mean_ms":round(sum(e["duration_ms"] for e in sample)/len(sample),1)})
    return {"scope":"Your last 50 recorded completed turns","turns":turns,"count":len(turns),
            "safety_stops":sum(t["action"] in {"blocked","refuse"} for t in turns),
            "clarifications":sum(t["action"]=="clarify" for t in turns),
            "mean_latency_ms":round(sum(t["latency_ms"] for t in turns)/len(turns),1) if turns else None,
            "model_attempts":len(attempts),"model_successes":sum(e["success"] for e in attempts),
            "fallbacks":sum(not e["success"] for e in models),
            "fallback_reasons":dict(Counter(e.get("reason","unknown") for e in models if not e["success"])),
            "input_tokens":sum(e.get("usage",{}).get("prompt_tokens",0) for e in attempts),
            "output_tokens":sum(e.get("usage",{}).get("completion_tokens",0) for e in attempts),
            "usage_complete":all(all(k in e.get("usage",{}) for k in ("prompt_tokens","completion_tokens")) for e in attempts),"tools":tools}


def evaluation_report():
    try:
        if REPORT.stat().st_size>2_000_000:return {"available":False}
        data=json.loads(REPORT.read_text(encoding="utf8"))
        samples={c["id"]:c for c in json.loads((ROOT/"data"/"intents.json").read_text(encoding="utf8"))}
        cases=[]
        for row in data["cases"]:
            if row.get("id") not in samples:continue
            cases.append({"id":row["id"],"text":samples[row["id"]]["text"],"success":row.get("success") is True,
                          "failures":[v for v in row.get("failures",[]) if v in FAILURES],
                          "violations":[v for v in row.get("violations",[]) if v in VIOLATIONS],
                          "latency_ms":number(row.get("latency_ms")),"total":number(row.get("total")),
                          "tool_calls":number(row.get("tool_calls")),"events":safe_trace(row.get("events",[]))})
        if len(cases)!=len(samples) or len({c["id"] for c in cases})!=len(samples):return {"available":False}
        return {"available":True,"generated_at":number(data.get("generated_at"),None),
                "mode":"LLM-assisted" if data.get("summary",{}).get("model_attempts") else "Deterministic (no provider calls)",
                "cases":cases,"count":len(cases),"passed":sum(c["success"] for c in cases),
                "violations":sum(len(c["violations"]) for c in cases),
                "mean_latency_ms":round(sum(c["latency_ms"] for c in cases)/len(cases),1)}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"available":False}
