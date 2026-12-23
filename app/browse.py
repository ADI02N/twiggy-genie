"""Owned discovery preferences; ordering remains in the commerce/MCP controller."""
import datetime
import time
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import insights
from .commerce import Problem, Profile, SearchFilters, normalized, strictest_diet


class ContextRef(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    kind: Literal["dish","restaurant"]
    id: str = Field(min_length=1,max_length=100)


class DeliveryAddress(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    label: str = Field(min_length=1,max_length=40)
    address: str = Field(min_length=1,max_length=500)
    city: str
    lat: float | None = Field(default=None,ge=-90,le=90,allow_inf_nan=False)
    lng: float | None = Field(default=None,ge=-180,le=180,allow_inf_nan=False)

    @field_validator("city")
    @classmethod
    def supported_city(cls,value):
        return Profile.city_name(value)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.lat is None)!=(self.lng is None):raise ValueError("Provide both coordinates or leave both empty")
        return self


def initialize(commerce):
    with commerce.db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS favourites(uid TEXT NOT NULL REFERENCES users(id),
            kind TEXT NOT NULL CHECK(kind IN ('restaurant','dish')), item_id TEXT NOT NULL,
            created REAL NOT NULL, PRIMARY KEY(uid,kind,item_id));
        CREATE TABLE IF NOT EXISTS recent_searches(id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL REFERENCES users(id), query TEXT NOT NULL COLLATE NOCASE,
            UNIQUE(uid,query));
        CREATE TABLE IF NOT EXISTS delivery_addresses(id TEXT PRIMARY KEY,
            uid TEXT NOT NULL REFERENCES users(id), label TEXT NOT NULL, address TEXT NOT NULL,
            city TEXT NOT NULL, lat REAL, lng REAL, created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS addresses_user ON delivery_addresses(uid,created);
        """)


def filters(commerce, user, params):
    params=dict(params)
    if "allergens" in params:params["allergens"]=params["allergens"].split(",")
    result=SearchFilters.model_validate(params).model_dump(exclude_none=True)
    current=insights.constraints(commerce.profile(user),commerce.chat_state(user))["current"]
    result["diet"]=strictest_diet(current["diet"],result.get("diet"))
    result["allergens"]=sorted(set(current["excluded"])|set(result.get("allergens",[])))
    for field,policy in (("max_price","max_total"),("max_eta_minutes","max_eta"),("max_spice","max_spice")):
        if current.get(policy) is not None:result[field]=min(result.get(field,current[policy]),current[policy])
    if current.get("min_spice") is not None:result["min_spice"]=max(result.get("min_spice",current["min_spice"]),current["min_spice"])
    return result


def favourite_ids(commerce,user):
    with commerce.db() as db:
        rows=db.execute("SELECT kind,item_id FROM favourites WHERE uid=? ORDER BY created DESC,item_id",(user,)).fetchall()
    return {kind:[r["item_id"] for r in rows if r["kind"]==kind] for kind in ("restaurant","dish")}


def save_favourite(commerce,user,kind,item_id,saved):
    catalogue=commerce.restaurants if kind=="restaurant" else commerce.dishes
    if item_id not in catalogue:raise Problem("Menu item not found","not_found",404)
    with commerce.db(True) as db:
        if saved:
            existing=db.execute("SELECT 1 FROM favourites WHERE uid=? AND kind=? AND item_id=?",(user,kind,item_id)).fetchone()
            if not existing and db.execute("SELECT count(*) FROM favourites WHERE uid=?",(user,)).fetchone()[0]>=200:
                raise Problem("You can save up to 200 favourites.")
            db.execute("INSERT OR IGNORE INTO favourites VALUES (?,?,?,?)",(user,kind,item_id,time.time()))
        else:db.execute("DELETE FROM favourites WHERE uid=? AND kind=? AND item_id=?",(user,kind,item_id))
    return favourite_ids(commerce,user)


def favourites(commerce,user):
    ids=favourite_ids(commerce,user);rules=filters(commerce,user,{})
    city=commerce.profile(user).city;entries=[];menus={}
    for kind in ("restaurant","dish"):
        for item_id in ids[kind]:
            raw=(commerce.restaurants if kind=="restaurant" else commerce.dishes).get(item_id)
            if not raw:continue
            r=raw if kind=="restaurant" else commerce.restaurants[raw["restaurant_id"]]
            if r["id"] not in menus:
                menus[r["id"]]=({d.id for d in commerce.menu(user,r["id"],**rules)} if r["city"]==city and r["is_open"] else set())
            available=bool(menus[r["id"]]) if kind=="restaurant" else item_id in menus[r["id"]]
            reason="" if available else "Outside your delivery city" if r["city"]!=city else "Restaurant is closed" if not r["is_open"] else "Does not match your current food rules"
            entries.append({"kind":kind,"id":item_id,"name":raw["name"],"restaurant_id":r["id"],"restaurant_name":r["name"],"city":r["city"],"cuisine":r["cuisine"],"available":available,"reason":reason})
    return {"favourites":ids,"items":entries}


def recent_searches(commerce,user,query=None,clear=False):
    with commerce.db(query is not None or clear) as db:
        if clear:db.execute("DELETE FROM recent_searches WHERE uid=?",(user,))
        if query is not None:
            query=" ".join(query.split())
            if query:
                db.execute("DELETE FROM recent_searches WHERE uid=? AND query=? COLLATE NOCASE",(user,query))
                db.execute("INSERT INTO recent_searches(uid,query) VALUES (?,?)",(user,query))
                db.execute("DELETE FROM recent_searches WHERE uid=? AND id NOT IN (SELECT id FROM recent_searches WHERE uid=? ORDER BY id DESC LIMIT 8)",(user,user))
        return [r["query"] for r in db.execute("SELECT query FROM recent_searches WHERE uid=? ORDER BY id DESC",(user,))]


def addresses(commerce,user):
    with commerce.db() as db:
        return [dict(row) for row in db.execute("SELECT id,label,address,city,lat,lng FROM delivery_addresses WHERE uid=? ORDER BY created,id",(user,))]


def address_entry(commerce,user,address_id):
    return next((row for row in addresses(commerce,user) if row["id"]==address_id),None)


def hours_status(open_hours: str | None) -> str:
    """Compute an honest open/closing message from listed IST hours (no fabricated live status)."""
    if not open_hours or "-" not in open_hours:
        return ""
    try:
        start_s, end_s = [p.strip() for p in open_hours.split("-", 1)]
        sh, sm = map(int, start_s.split(":"))
        eh, em = map(int, end_s.split(":"))
        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        now = datetime.datetime.now(ist)
        cur = now.hour * 60 + now.minute
        start_m, end_m = sh * 60 + sm, eh * 60 + em
        if start_m <= cur < end_m:
            left = end_m - cur
            if left < 60:
                return f"Closes in {left} min (IST schedule)"
            return f"Open now · closes in {left // 60}h {left % 60}m (IST schedule)"
        if cur < start_m:
            return f"Opens at {start_s} IST (schedule)"
        return f"Past listed hours ({end_s} IST)"
    except (ValueError, TypeError):
        return ""


def write_address(commerce,user,value=None,address_id=None,delete=False):
    with commerce.db(True) as db:
        if address_id and not db.execute("SELECT 1 FROM delivery_addresses WHERE uid=? AND id=?",(user,address_id)).fetchone():
            raise Problem("Saved address not found","not_found",404)
        if delete:db.execute("DELETE FROM delivery_addresses WHERE uid=? AND id=?",(user,address_id))
        elif address_id:
            db.execute("UPDATE delivery_addresses SET label=?,address=?,city=?,lat=?,lng=? WHERE uid=? AND id=?",(value.label,value.address,value.city,value.lat,value.lng,user,address_id))
        else:
            if db.execute("SELECT count(*) FROM delivery_addresses WHERE uid=?",(user,)).fetchone()[0]>=10:raise Problem("You can save up to 10 delivery addresses.")
            db.execute("INSERT INTO delivery_addresses VALUES (?,?,?,?,?,?,?,?)",(uuid.uuid4().hex,user,value.label,value.address,value.city,value.lat,value.lng,time.time()))
    return addresses(commerce,user)


def select_address(commerce,user,address_id):
    entry=address_entry(commerce,user,address_id)
    if entry is None:raise Problem("Saved address not found","not_found",404)
    profile=commerce.profile(user).model_dump()
    profile.update({key:entry[key] for key in ("address","city","lat","lng")})
    return commerce.update_profile(user,Profile.model_validate(profile))


def home_sections(commerce,user,restaurants):
    pool=[d for r in restaurants for d in r["matching_dishes"]]
    ids=favourite_ids(commerce,user);cuisines=set()
    for rid in ids["restaurant"]:
        if rid in commerce.restaurants:cuisines.add(commerce.restaurants[rid]["cuisine"])
    for did in ids["dish"]:
        if did in commerce.dishes:cuisines.add(commerce.restaurants[commerce.dishes[did]["restaurant_id"]]["cuisine"])
    for order in commerce.history(user):
        if order.status!="CANCELLED":cuisines.update(item.dish.cuisine for item in order.cart.items)
    preferred=[d for d in pool if d["cuisine"] in cuisines]
    cap=min(300,commerce.profile(user).budget)
    used=set()
    def ranked(items):
        ordered=sorted(items,key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
        fresh=[d for d in ordered if d["id"] not in used]
        chosen=(fresh if len(fresh)>=4 else fresh+[d for d in ordered if d["id"] in used])[:4]
        used.update(d["id"] for d in chosen)
        return chosen
    sections=[{"title":"Inspired by your tastes" if preferred else "Picked for your food preferences",
               "subtitle":"Cuisines from your favourites and past orders, matched to your current food rules." if preferred else "Eligible menu picks based on your delivery city, diet and current food rules.",
               "dishes":ranked(preferred or pool)},
              {"title":f"Good food under ₹{cap:,}","subtitle":"Per portion, within your saved budget preference. Your final cart is reviewed separately.","dishes":ranked([d for d in pool if d["price"]<=cap])},
              {"title":"On your table sooner","subtitle":"Menu picks with an estimated arrival of 30 minutes or less.","dishes":ranked([d for d in pool if d["eta_minutes"]<=30])}]
    return [s for s in sections if s["dishes"]]


def compare(commerce,user,ids,params):
    if not 1<=len(ids)<=3 or len(set(ids))!=len(ids) or any(not i or len(i)>100 for i in ids):raise Problem("Choose one to three different dishes.")
    rules=filters(commerce,user,params);menus={};dishes=[];unavailable=[]
    for item_id in ids:
        raw=commerce.dishes.get(item_id)
        if raw is None:raise Problem("Dish not found","not_found",404)
        r=commerce.restaurants[raw["restaurant_id"]]
        if r["id"] not in menus:
            menus[r["id"]]={d.id:d.model_dump() for d in commerce.menu(user,r["id"],**rules)} if r["is_open"] and r["city"]==commerce.profile(user).city else {}
        if item_id in menus[r["id"]]:dishes.append(menus[r["id"]][item_id])
        else:unavailable.append(item_id)
    cart=commerce.cart(user).model_dump();profile=commerce.profile(user);state=commerce.chat_state(user)
    state={k:v for k,v in state.items() if k not in ("choice_replace_id","choice_quantity")}
    return {"dishes":dishes,"unavailable":unavailable,"cart_total":cart["total"],
            "constraints":insights.constraints(profile,state),
            "recommendation_reasons":insights.recommendation_reasons(profile,state,cart,dishes)}


def _dish_policy_reason(commerce,raw,dish_obj,profile,policy):
    reason=commerce.unsafe(raw,profile,policy["excluded"],policy["diet"])
    if reason:
        return reason
    if policy.get("max_eta") is not None and dish_obj.eta_minutes>policy["max_eta"]:
        return f"Estimated {dish_obj.eta_minutes} min exceeds your {policy['max_eta']}-min limit."
    if policy.get("min_spice") is not None and dish_obj.spice_level<policy["min_spice"]:
        return f"Spice {dish_obj.spice_level}/5 is below your {policy['min_spice']}/5 minimum."
    if policy.get("max_spice") is not None and dish_obj.spice_level>policy["max_spice"]:
        return f"Spice {dish_obj.spice_level}/5 exceeds your {policy['max_spice']}/5 maximum."
    return None


def context_view(commerce,user,raw_ref):
    """Revalidate a selected dish/restaurant context using whitelisted catalogue facts only."""
    if not raw_ref or not isinstance(raw_ref,dict):
        return None
    kind=raw_ref.get("kind")
    item_id=raw_ref.get("id")
    if kind not in ("dish","restaurant") or not isinstance(item_id,str) or not item_id.strip():
        return None
    profile=commerce.profile(user)
    state=commerce.chat_state(user)
    policy=insights.constraints(profile,state)["current"]
    cart=commerce.cart(user).model_dump()
    cart_count=sum(i["quantity"] for i in cart["items"])
    if kind=="dish":
        raw=commerce.dishes.get(item_id)
        if not raw:
            return {"kind":"dish","id":item_id,"name":"Unavailable dish","available":False,"eligible":False,
                    "reason":"This dish is no longer in the catalogue.","cart_total":cart["total"],"cart_count":cart_count}
        r=commerce.restaurants[raw["restaurant_id"]]
        dish_obj=commerce.dish(raw,profile)
        available=r["city"]==profile.city and bool(r["is_open"])
        reason=_dish_policy_reason(commerce,raw,dish_obj,profile,policy)
        in_cart=next((i["quantity"] for i in cart["items"] if i["dish"]["id"]==item_id),0)
        proposed_total=cart["total"]+dish_obj.price
        max_total=policy.get("max_total")
        fits_budget=None if max_total is None else proposed_total<=max_total
        return {
            "kind":"dish","id":dish_obj.id,"name":dish_obj.name,
            "restaurant_id":dish_obj.restaurant_id,"restaurant_name":dish_obj.restaurant_name,
            "city":r["city"],"cuisine":dish_obj.cuisine,"price":dish_obj.price,
            "eta_minutes":dish_obj.eta_minutes,"rating":dish_obj.rating,
            "veg_type":dish_obj.veg_type,"jain_friendly":dish_obj.jain_friendly,
            "spice_level":dish_obj.spice_level,"allergens":dish_obj.allergens,
            "is_open":bool(r["is_open"]),"available":available,"eligible":available and reason is None,
            "reason":reason,"in_cart_quantity":in_cart,"proposed_total":proposed_total,
            "fits_budget":fits_budget,"cart_total":cart["total"],"cart_count":cart_count,
        }
    raw_r=commerce.restaurants.get(item_id)
    if not raw_r:
        return {"kind":"restaurant","id":item_id,"name":"Unavailable restaurant","available":False,"eligible":False,
                "reason":"This restaurant is no longer in the catalogue.","cart_total":cart["total"],"cart_count":cart_count}
    available=raw_r["city"]==profile.city and bool(raw_r["is_open"])
    eligible_dishes=[]
    if available:
        for raw_d in commerce.by_restaurant[raw_r["id"]]:
            d_obj=commerce.dish(raw_d,profile)
            if _dish_policy_reason(commerce,raw_d,d_obj,profile,policy) is None:
                eligible_dishes.append(d_obj)
    reason=(
        f"Outside your delivery city ({profile.city})." if raw_r["city"]!=profile.city else
        "This restaurant is currently closed." if not raw_r["is_open"] else
        "No dishes here match your current food rules." if not eligible_dishes else None
    )
    return {
        "kind":"restaurant","id":raw_r["id"],"name":raw_r["name"],
        "city":raw_r["city"],"cuisine":raw_r["cuisine"],"rating":raw_r["rating"],
        "is_open":bool(raw_r["is_open"]),"open_hours":raw_r.get("open_hours",""),
        "price_band":raw_r.get("price_band"),"available":available,"eligible":bool(eligible_dishes),
        "eligible_count":len(eligible_dishes),
        "min_price":min((d.price for d in eligible_dishes),default=None),
        "max_price":max((d.price for d in eligible_dishes),default=None),
        "min_eta":min((d.eta_minutes for d in eligible_dishes),default=None),
        "max_eta":max((d.eta_minutes for d in eligible_dishes),default=None),
        "reason":reason,"cart_total":cart["total"],"cart_count":cart_count,
    }


def set_context(commerce,user,raw_ref):
    """Persist or clear selected context without altering policy, cart, revisions or consent."""
    state=commerce.chat_state(user)
    if raw_ref is None:
        state.pop("selected_context",None)
        commerce.chat_state(user,state)
        return None
    ref=ContextRef.model_validate(raw_ref)
    catalogue=commerce.dishes if ref.kind=="dish" else commerce.restaurants
    if ref.id not in catalogue:
        raise Problem("Selected item not found","not_found",404)
    state["selected_context"]={"kind":ref.kind,"id":ref.id}
    commerce.chat_state(user,state)
    return context_view(commerce,user,state["selected_context"])


def empty_diagnosis(commerce,user,params,applied_filters,restaurant_id=None):
    """Explain zero-result discovery/menu responses using actual catalogue checks."""
    profile=commerce.profile(user)
    state=commerce.chat_state(user)
    policy=insights.constraints(profile,state)["current"]
    saved_diet=profile.diet
    saved_allergens=set(profile.allergens)
    req_diet=state.get("diet")
    req_allergens=set(state.get("excluded",[]))
    hard=filters(commerce,user,{})

    def passes_hard(raw_d,r_obj):
        if r_obj["city"]!=profile.city or not r_obj["is_open"]:
            return False
        d_obj=commerce.dish(raw_d,profile)
        return _dish_policy_reason(commerce,raw_d,d_obj,profile,policy) is None

    def matches_dish_filters(raw_d,r_obj,f):
        if commerce.unsafe(raw_d,profile,f.get("allergens") or [],"veg" if f.get("veg") else f.get("diet")):
            return False
        d_obj=commerce.dish(raw_d,profile)
        q=normalized(f.get("query") or "")
        hay=normalized(d_obj.name if restaurant_id else f"{d_obj.name} {r_obj['name']} {r_obj['cuisine']}")
        if q and not all(w in hay for w in q.split()):
            return False
        if f.get("cuisine") and not restaurant_id and normalized(f["cuisine"]) not in normalized(r_obj["cuisine"]):
            return False
        if f.get("min_rating") is not None:
            rating=d_obj.rating if restaurant_id else r_obj["rating"]
            if rating<f["min_rating"]:
                return False
        if f.get("max_price") is not None and d_obj.price>f["max_price"]:
            return False
        if f.get("max_eta_minutes") is not None and d_obj.eta_minutes>f["max_eta_minutes"]:
            return False
        if f.get("min_spice") is not None and d_obj.spice_level<f["min_spice"]:
            return False
        if f.get("max_spice") is not None and d_obj.spice_level>f["max_spice"]:
            return False
        return True

    def count_with(f,rid=None):
        rows=[commerce.restaurants[rid]] if rid else [r for r in commerce.restaurants.values() if r["city"]==profile.city and r["is_open"]]
        total=0
        for r_obj in rows:
            if not r_obj["is_open"] or r_obj["city"]!=profile.city:
                continue
            for raw_d in commerce.by_restaurant[r_obj["id"]]:
                if matches_dish_filters(raw_d,r_obj,f):
                    total+=1
        return total

    def eligible_alternatives(prefer_cuisine=None):
        items=[]
        for r_obj in commerce.restaurants.values():
            if r_obj["city"]!=profile.city or not r_obj["is_open"]:
                continue
            if restaurant_id and r_obj["id"]==restaurant_id:
                continue
            for raw_d in commerce.by_restaurant[r_obj["id"]]:
                if passes_hard(raw_d,r_obj):
                    items.append(commerce.dish(raw_d,profile).model_dump())
        items.sort(key=lambda d:(0 if prefer_cuisine and normalized(prefer_cuisine) in normalized(d["cuisine"]) else 1,-d["rating"],d["eta_minutes"],d["price"],d["id"]))
        return items[:4]

    # Identify strictly optional browse filters supplied by the caller.
    optional_keys=[]
    if params.get("query","").strip():
        optional_keys.append(("query","Clear search term"))
    if not restaurant_id and params.get("cuisine","").strip():
        optional_keys.append(("cuisine","Show all cuisines"))
    if params.get("max_price") not in (None,""):
        if hard.get("max_price") is None or int(params["max_price"])<hard["max_price"]:
            optional_keys.append(("max_price","Remove dish-price filter"))
    if params.get("max_eta_minutes") not in (None,""):
        if hard.get("max_eta_minutes") is None or int(params["max_eta_minutes"])<hard["max_eta_minutes"]:
            optional_keys.append(("max_eta_minutes","Remove arrival-time filter"))
    if params.get("min_rating") not in (None,""):
        optional_keys.append(("min_rating","Remove minimum rating filter"))
    if params.get("diet") and strictest_diet(policy["diet"],params["diet"])!=policy["diet"]:
        optional_keys.append(("diet","Use saved diet filter"))
    if params.get("min_spice") not in (None,""):
        if hard.get("min_spice") is None or int(params["min_spice"])>hard["min_spice"]:
            optional_keys.append(("min_spice","Remove minimum spice filter"))
    if params.get("max_spice") not in (None,""):
        if hard.get("max_spice") is None or int(params["max_spice"])<hard["max_spice"]:
            optional_keys.append(("max_spice","Remove maximum spice filter"))
    extra_allergens=[a for a in (params.get("allergens","").split(",") if isinstance(params.get("allergens"),str) else []) if a and a not in policy["excluded"]]
    if extra_allergens:
        optional_keys.append(("allergens","Remove extra browse allergen filters"))

    adjustments=[]
    for key,label in optional_keys:
        relaxed=dict(applied_filters)
        if key in hard:
            relaxed[key]=hard[key]
        else:
            relaxed.pop(key,None)
        if key=="veg":
            relaxed.pop("veg",None)
        matched=count_with(relaxed,restaurant_id)
        if matched>0:
            adjustments.append({"filter":key,"label":label,"matching_count":matched,"kind":"optional"})

    optional_only_total=count_with(hard,restaurant_id) if optional_keys else 0
    if optional_keys and not adjustments and optional_only_total>0:
        adjustments.append({"filter":"all_optional","label":"Reset optional browse filters","matching_count":optional_only_total,"kind":"optional"})
    reasons=[]
    hard_block_counts={}
    request_limited=False
    q_norm=normalized(params.get("query","") or "")
    cuisine_norm=normalized(params.get("cuisine","") or "")

    def matches_text(raw_d,r_obj):
        hay=normalized(raw_d["name"] if restaurant_id else f"{raw_d['name']} {r_obj['name']} {r_obj['cuisine']}")
        if q_norm and not all(w in hay for w in q_norm.split()):
            return False
        if cuisine_norm and not restaurant_id and cuisine_norm not in normalized(r_obj["cuisine"]):
            return False
        return True

    if restaurant_id:
        r_obj=commerce.restaurants[restaurant_id]
        if not r_obj["is_open"]:
            return {
                "kind":"closed_restaurant",
                "summary":f"{r_obj['name']} is currently closed, so its menu cannot be ordered right now.",
                "combined":False,
                "reasons":[{"type":"closed_restaurant","label":f"Closed for orders (listed hours: {r_obj.get('open_hours') or 'not listed'})","count":None}],
                "adjustments":[],
                "request_limit_note":None,
                "alternatives":eligible_alternatives(r_obj["cuisine"]),
            }
        scope_restaurants=[r_obj]
    else:
        closed_matches=0
        other_city_matches=0
        other_cities=set()
        open_city_text_matches=0
        for r_obj in commerce.restaurants.values():
            if any(matches_text(raw_d,r_obj) for raw_d in commerce.by_restaurant[r_obj["id"]]):
                if r_obj["city"]!=profile.city:
                    other_city_matches+=1
                    other_cities.add(r_obj["city"])
                elif not r_obj["is_open"]:
                    closed_matches+=1
                else:
                    open_city_text_matches+=1
        scope_restaurants=[r for r in commerce.restaurants.values() if r["city"]==profile.city and r["is_open"]]
        city_list=", ".join(sorted(other_cities))
        if closed_matches:
            reasons.append({"type":"closed_restaurant","label":f"{closed_matches} matching restaurant(s) in {profile.city} are currently closed.","count":closed_matches})
        if other_city_matches and open_city_text_matches==0:
            reasons.append({"type":"city_mismatch","label":f"Matching food exists in {city_list} ({other_city_matches} restaurant(s)), outside {profile.city}. Your city is never changed automatically.","count":other_city_matches})

    # Measure hard-rule blocks over dishes matching the text query/cuisine in open same-city restaurants.
    saved_diet_blocks=saved_allergen_blocks=req_diet_blocks=req_allergen_blocks=budget_blocks=eta_blocks=spice_blocks=text_dish_count=0
    for r_obj in scope_restaurants:
        for raw_d in commerce.by_restaurant[r_obj["id"]]:
            if not matches_text(raw_d,r_obj):
                continue
            text_dish_count+=1
            d_obj=commerce.dish(raw_d,profile)
            if commerce.unsafe(raw_d,profile,(),None):
                # Distinguish saved diet vs saved allergens accurately.
                no_allergen_profile=profile.model_copy(update={"allergens":[]})
                if commerce.unsafe(raw_d,no_allergen_profile,(),None):
                    saved_diet_blocks+=1
                if set(d_obj.allergens)&saved_allergens:
                    saved_allergen_blocks+=1
            if req_diet and strictest_diet(saved_diet,req_diet)!=saved_diet and commerce.unsafe(raw_d,profile.model_copy(update={"diet":req_diet}),(),None) and not commerce.unsafe(raw_d,profile,(),None):
                req_diet_blocks+=1
            extra_req_allergens=req_allergens-saved_allergens
            if extra_req_allergens and (set(d_obj.allergens)&extra_req_allergens):
                req_allergen_blocks+=1
            if policy.get("max_total") is not None and d_obj.price>policy["max_total"]:
                budget_blocks+=1
            if policy.get("max_eta") is not None and d_obj.eta_minutes>policy["max_eta"]:
                eta_blocks+=1
            low,high=policy.get("min_spice"),policy.get("max_spice")
            if (low is not None and d_obj.spice_level<low) or (high is not None and d_obj.spice_level>high):
                spice_blocks+=1

    if saved_diet_blocks:
        reasons.append({"type":"saved_rule","label":f"{saved_diet_blocks} dish(es) excluded by your saved diet ({saved_diet}).","count":saved_diet_blocks})
    if saved_allergen_blocks:
        reasons.append({"type":"saved_rule","label":f"{saved_allergen_blocks} dish(es) excluded by your saved allergen exclusions.","count":saved_allergen_blocks})
    if req_diet_blocks:
        reasons.append({"type":"request_limit","label":f"{req_diet_blocks} dish(es) excluded by your active request diet ({req_diet}).","count":req_diet_blocks})
        request_limited=True
    if req_allergen_blocks:
        reasons.append({"type":"request_limit","label":f"{req_allergen_blocks} dish(es) excluded by your active request allergen exclusions.","count":req_allergen_blocks})
        request_limited=True
    if budget_blocks:
        reasons.append({"type":"request_limit","label":f"{budget_blocks} dish(es) exceed your active ₹{policy['max_total']:,} hard budget limit.","count":budget_blocks})
        request_limited=True
    if eta_blocks:
        reasons.append({"type":"request_limit","label":f"{eta_blocks} dish(es) exceed your active {policy['max_eta']}-min arrival limit.","count":eta_blocks})
        request_limited=True
    if spice_blocks:
        reasons.append({"type":"request_limit","label":f"{spice_blocks} dish(es) fall outside your active spice range.","count":spice_blocks})
        request_limited=True

    if optional_keys and any(a["filter"]=="all_optional" for a in adjustments):
        reasons.append({"type":"optional_filter","label":f"Your combination of optional browse filters leaves 0 matches ({optional_only_total} eligible dishes match without them).","count":optional_only_total})
    elif adjustments:
        reasons.append({"type":"optional_filter","label":"One or more optional browse filters narrowed these results to zero.","count":optional_only_total})

    if text_dish_count==0 and not any(r["type"] in ("closed_restaurant","city_mismatch") for r in reasons):
        kind="no_catalogue_match"
        summary="No dishes in the catalogue matched this search in your delivery city."
        reasons.insert(0,{"type":"no_match","label":"No matching dishes found in open restaurants in "+profile.city+".","count":0})
    elif any(r["type"]=="city_mismatch" for r in reasons) and text_dish_count==0:
        kind="city_mismatch"
        summary=f"Matching food exists in {city_list}, but not in open {profile.city} restaurants."
    elif any(r["type"]=="closed_restaurant" for r in reasons) and text_dish_count==0:
        kind="closed_restaurant"
        summary=f"Matching restaurants in {profile.city} are currently closed."
    elif adjustments or (optional_keys and optional_only_total>0):
        kind="filter_combination"
        summary="No dishes match all active filters together. You can adjust optional browse filters below without relaxing your saved food rules." if not request_limited else "Multiple browse filters and active food limits combine to leave no matches."
    elif restaurant_id:
        kind="restricted_menu"
        summary="No dishes from this restaurant meet your current saved rules and active limits."
    else:
        kind="filter_combination"
        summary="Multiple active food rules and limits combine to leave no matching dishes in "+profile.city+"."

    combined=len([r for r in reasons if r["type"] in ("saved_rule","request_limit","optional_filter","closed_restaurant","city_mismatch")])>1 or (bool(optional_keys) and not adjustments and optional_only_total>0)
    request_limit_note="Active request limits stay in effect. To change them explicitly, tell Genie or start a New chat." if request_limited else None
    prefer_cuisine=commerce.restaurants[restaurant_id]["cuisine"] if restaurant_id else params.get("cuisine") or None
    return {
        "kind":kind,
        "summary":summary,
        "combined":combined,
        "reasons":reasons,
        "adjustments":adjustments,
        "request_limit_note":request_limit_note,
        "alternatives":eligible_alternatives(prefer_cuisine),
    }
