from __future__ import annotations

import difflib
import json
import re
import time
from typing import Literal
from pydantic import BaseModel, Field
from dataclasses import dataclass, field
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .commerce import ALLERGENS, ALIASES, Commerce, Profile, expand_allergen, normalized, cart_conflict, strictest_diet
from . import browse, group_genie, llm
from .language import translate, time_recommendation

_UNSET = object()

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
           "seven": 7, "eight": 8, "nine": 9, "ten": 10}
LIGHT = ["idli", "salad", "khichdi", "upma", "sprouts", "jeera rice", "lemon rice"]
DESSERT = ["brownie", "custard", "gulab jamun", "rasmalai", "chikki"]
CUISINES = ["South Indian", "North Indian", "Chinese", "Biryani", "Street Food", "Desserts", "Healthy", "Seafood"]


class CartEdit(BaseModel):
    dish_id: str = Field(default="", max_length=100)
    replace_dish_id: str = Field(default="", max_length=100)
    quantity: int = Field(default=1, ge=0, le=99, strict=True)
    mode: Literal["set", "remove", "choose", "add", "replace", "preview", "reorder", "clear", "group"]
    order_id: str = Field(default="", max_length=100)
    group_id: str = Field(default="", max_length=100)


@dataclass
class Intent:
    query: str = ""
    cuisine: str | None = None
    diet: str | None = None
    restaurant_name: str | None = None
    quantity: int = 1
    max_total: int | None = None
    max_eta: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    excluded: list[str] = field(default_factory=list)
    category: str | None = None
    explicit_quantity: bool = False
    needs_clarification: bool = False
    unidentified_avoidance: bool = False
    unsupported_restrictions: list[str] = field(default_factory=list)


def parse(text: str, dish_names: list[str]) -> Intent:
    text = translate(text)
    t = normalized(text)
    i = Intent()
    lower = text.lower()
    for money in re.finditer(
            r"\b(?:under|below|within|budget(?:\s+(?:of|to|is))?|max(?:imum)?|less than|up to)\s*[:=]?\s*"
            r"(?:rs\.?|inr|₹)?\s*(\d+(?:,\d{3})*)\b", lower):
        # A unit belongs to its number: an arrival limit is never a rupee limit.
        if not re.match(r"\s*(?:minutes?|mins?|hours?|hrs?|seconds?|secs?)\b", lower[money.end():]):
            i.max_total = int(money[1].replace(",", ""))
    eta = re.search(r"\b(?:within|in|under|below|arrives in|less than|up to)\s*(\d+)\s*(?:minutes?|mins?)\b", t)
    if eta:
        i.max_eta = int(eta[1])
    if re.search(r"\b(?:less spicy|mild|not spicy|low spice)\b", t):
        i.max_spice = 2
    elif "spicy" in t or "teekha" in t:
        i.min_spice = 4
    if "jain" in t:
        i.diet = "jain"
    elif "eggetarian" in t:
        i.diet = "eggetarian"
    elif re.search(r"\b(?:vegetarian|veg)\b", t) and "non veg" not in t:
        i.diet = "veg"
    aliases = {normalized(a): expand_allergen(a) for a in ALLERGENS | set(ALIASES)}
    allergen = r"(?:" + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True)) + r")\b"
    # Keep separators until exclusion lists have been parsed. Consume only named
    # allergens after conjunctions, so 'no peanuts and add dairy' stays distinct.
    exclusions = lower.replace("’", "'").replace("_", " ").replace("-", " ")
    connector = r"(?:\s*,\s*(?:(?:and|or|aur)\s+)?|\s+(?:and|or|aur)\s+|\s*[&+]\s*)"
    allergen_group = r"(" + allergen + r"(?:" + connector + allergen + r")*)"
    matched_spans: list[tuple[int, int]] = []
    if re.search(r"\beggless\b", lower):
        i.excluded.append("egg")
    # English prefix exclusions ("no peanuts", "allergic to nuts", "can't eat peanuts", "without ground nuts")
    for match in re.finditer(
        r"\b(?:no|without|avoid(?:ing)?|allergic to|free of|allergy (?:to|for|from|of|against)|"
        r"intolerant to|sensitive to|can'?t (?:eat|have)|cannot (?:eat|have)|"
        r"don'?t (?:eat|want|have|include|add|use|put)|do not (?:eat|want|have|include|add|use|put)|"
        r"unable to (?:eat|have)|exclude|skip|minus|except)\s+"
        + allergen_group,
        exclusions,
    ):
        matched_spans.append(match.span())
        for a in re.finditer(allergen, match[1]):
            i.excluded.extend(aliases[a.group()])
    # English & Hinglish suffix exclusions ("nut allergy", "peanut-free", "moongfali se allergy hai", "peanut nahi")
    for match in re.finditer(
        r"\b" + allergen_group + r"\s+(?:allerg(?:y|ic|ies)|intoleran(?:t|ce)|sensitiv(?:e|ity)|free|"
        r"(?:se|ki|ka|ke)\s+(?:allerg(?:y|ic|ies)|dikkat|problem|mana)|"
        r"nahi|nahin|mat|hata(?:o|na)?|chhod(?:o|na)?|chod(?:o|na)?|nikal(?:o|na)?)\b",
        exclusions,
    ):
        matched_spans.append(match.span())
        for a in re.finditer(allergen, match[1]):
            i.excluded.extend(aliases[a.group()])
    i.excluded = sorted(set(i.excluded))
    # Blank recognized exclusion spans and check for unidentified allergy/avoidance wording.
    residual_chars = list(exclusions)
    for start, end in matched_spans:
        for idx in range(start, end):
            residual_chars[idx] = " "
    residual = " ".join("".join(residual_chars).split())
    if (
        re.search(r"\b(?:allerg(?:y|ic|ies)|intoleran(?:t|ce)|sensitiv(?:e|ity)|anaphylax\w*|celiac|coeliac|vegan|plant[- ]based|halal|kosher|keto|paleo|lactose)\b", residual)
        or re.search(r"\b(?:(?:can'?t|cannot|don'?t|do not|unable to|won'?t)\s+(?:eat|have|tolerate|take)|avoid(?:ing)?|allergic to|intolerant to|sensitive to|free of)\s+(?!wait\b|decide\b|know\b)[a-z]+", residual)
        or re.search(r"\bwithout\s+(?!(?:delay|fail|rush|confirmation|confirming|relaxing|changing|limits?|filters?|preference|spice|spicy|heat|chili|chilli)\b)[a-z]+", residual)
        or re.search(r"\b(?:se|ki|ka|ke)\s+(?:allerg(?:y|ic|ies)|dikkat|problem|mana)\b", residual)
    ):
        i.unidentified_avoidance = True
    qty = re.search(r"\b(?:for|make it|quantity)\s+(\d+|"+ "|".join(NUMBERS)+r")\b", t)
    if not qty:
        qty = re.search(r"\b(\d+|"+ "|".join(NUMBERS)+r")\s+(?:paneer|chicken|veg|egg|dosa|biryani|idli|serving|portion|bowl|plate)s?\b", t)
    if qty:
        i.quantity = max(1, min(99, int(qty[1]) if qty[1].isdigit() else NUMBERS[qty[1]]))
        i.explicit_quantity = True
    names = sorted({normalized(n.split(" (")[0]) for n in dish_names}, key=len, reverse=True)
    for name in names:
        if re.search(r"\b"+re.escape(name)+r"s?\b", t):
            i.query = name
            break
    if not i.query:
        for name in ("chicken biryani", "paneer biryani", "biryani", "paneer", "chicken", "mutton", "fish", "prawn", "crab", "shrimp", "dosa", "pizza", "burger", "noodles", "rice", "salad"):
            if re.search(r"\b"+re.escape(name)+r"s?\b", t):
                i.query = name
                break
    for cuisine in CUISINES:
        if normalized(cuisine) in t and not (cuisine == "Biryani" and i.query):
            i.cuisine = cuisine
            break
    if "dessert" in t or "sweet" in t:
        i.category = "dessert"
        i.cuisine = None
    if "light" in t or "healthy" in t:
        i.category = "light"
        i.cuisine = None
    restaurant = re.search(r"\bfrom\s+([a-z ]+?\s+\d+)(?:\b|$)", t)
    if restaurant:
        i.restaurant_name = restaurant[1]
    return i


class ToolClient:
    def __init__(self, session, events, sync=None):
        self.session, self.events = session, events
        self.sync = sync

    async def call(self, name, **args):
        if self.sync:
            self.sync()
        start = time.perf_counter()
        result = await self.session.call_tool(name, args)
        elapsed = round((time.perf_counter()-start)*1000, 1)
        event={"type": "tool", "name": name, "arguments": args,
                            "duration_ms": elapsed, "success": not result.isError}
        self.events.append(event)
        if result.isError:
            event["summary"]="Request rejected"
            raise ValueError(" ".join(getattr(c, "text", "") for c in result.content))
        data = result.structuredContent
        data=(data["result"] if set(data)=={"result"} else data) if data is not None else json.loads(result.content[0].text)
        if isinstance(data,list):event["summary"]=f"Returned {len(data)} results"
        elif isinstance(data,dict):
            cart=data.get("cart",data)
            if "total" in cart:event["summary"]=f"Cart ₹{cart['total']} · {len(cart.get('items',[]))} dishes"
            elif "status" in data:event["summary"]="Status: "+str(data["status"])
        return data


class Genie:
    """LLM-assisted intent parsing; deterministic execution/confirmation through actual MCP."""
    def __init__(self, commerce: Commerce, app, use_llm=True):
        self.commerce, self.app = commerce, app
        self.use_llm = use_llm
        self.names = [d["name"] for d in commerce.dishes.values()]

    CONTEXT_FIELDS = ("max_total", "max_eta", "min_spice", "max_spice", "excluded", "diet",
                      "query", "cuisine", "category", "restaurant_name", "quantity", "clarifying")

    @staticmethod
    def _remember(profile, state, intent):
        """Merge before any early return, including failed searches and refusals."""
        state["excluded"] = sorted(set(profile.allergens) | set(state.get("excluded", [])) | set(intent.excluded))
        state["diet"] = strictest_diet(profile.diet,state.get("diet"),intent.diet)
        for name in ("max_total", "max_eta"):
            if getattr(intent, name) is not None:
                state[name] = getattr(intent, name)
        # An explicit mild/spicy correction replaces the earlier opposite bound.
        if intent.min_spice is not None or intent.max_spice is not None:
            for name in ("min_spice", "max_spice"):
                state.pop(name, None)
                if getattr(intent, name) is not None:
                    state[name] = getattr(intent, name)
        for name in ("query", "cuisine", "category", "restaurant_name"):
            if getattr(intent, name):
                state[name] = getattr(intent, name)
        if intent.explicit_quantity:
            state["quantity"] = intent.quantity
        for name in Genie.CONTEXT_FIELDS:
            if name in state and hasattr(intent, name):
                setattr(intent, name, state[name])
        return intent

    _cart_conflict = staticmethod(cart_conflict)

    async def _interpret(self, message, profile, intent, events, context=None):
        if not self.use_llm:
            return intent
        extracted = await llm.extract(message, profile, context or {}, events)
        if extracted is None:
            return intent
        # Explicit grammar-derived constraints win over model suggestions.
        named_dish = bool(intent.query)
        if extracted.query:
            generic = {"vegetarian", "nonvegetarian", "jain", "eggetarian", "food", "meal", "meals", "dinner", "lunch", "breakfast", "spicy", "mild", "something",
                       "choice", "choices", "option", "options", "suggestion", "suggestions"}
            extracted.query = " ".join(w for w in normalized(extracted.query).split() if w not in generic)
        for attr in ("query", "cuisine", "category", "restaurant_name", "max_total", "max_eta", "diet"):
            if named_dish and attr in ("cuisine", "category"):
                continue
            if getattr(intent, attr) in (None, "") and getattr(extracted, attr) is not None:
                setattr(intent, attr, getattr(extracted, attr))
        if intent.min_spice is None and intent.max_spice is None:
            intent.min_spice, intent.max_spice = extracted.min_spice, extracted.max_spice
        if not intent.explicit_quantity and extracted.quantity is not None:
            intent.quantity, intent.explicit_quantity = extracted.quantity, True
        intent.excluded = sorted(set(intent.excluded) | set(extracted.excluded))
        intent.needs_clarification = extracted.needs_clarification
        intent.unsupported_restrictions = extracted.unsupported_restrictions
        return intent

    async def turn(self, token, message, event_sink=None, edit: CartEdit | None = None, context=_UNSET):
        from . import insights
        uid = self.commerce.auth(token)
        if context is not _UNSET:
            browse.set_context(self.commerce, uid, context)
        state = self.commerce.chat_state(uid)
        profile = self.commerce.profile(uid)
        selected_ctx = browse.context_view(self.commerce, uid, state.get("selected_context"))
        class Events(list):
            def append(self, item):
                super().append(item)
                if event_sink:
                    event_sink(item)
        events = Events()
        start = time.perf_counter()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://testserver",
                                     headers={"Authorization": "Bearer "+token}, timeout=30) as http:
            async with streamable_http_client("http://testserver/mcp", http_client=http) as (r, w, _):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    last_synced = [json.dumps(state, sort_keys=True)]
                    def _sync_state():
                        snap = json.dumps(state, sort_keys=True)
                        if snap != last_synced[0]:
                            self.commerce.chat_state(uid, state)
                            last_synced[0] = snap
                    tools = ToolClient(session, events, _sync_state)
                    tools.token = token
                    try:
                        response, action = (await self._edit(tools, profile, state, edit) if edit is not None
                                            else await self._run(tools, profile, state, message, selected_context=selected_ctx))
                    except ValueError as e:
                        state.pop("confirmation_id", None)
                        response, action = str(e), "blocked"
                    cart = await tools.call("view_cart")
        if note:=state.pop("recommendation_note",""):
            response=note+response
        did_you_mean = state.pop("did_you_mean", [])
        safe_alternatives = state.pop("safe_alternatives", [])
        if json.dumps(state, sort_keys=True) != last_synced[0]:
            self.commerce.chat_state(uid, state)
        self.commerce.messages(uid,[("user",message if edit is None else {"reorder":"Reorder a previous order","clear":"Clear cart","group":"Prepare group order","replace":"Replace cart item"}.get(edit.mode,"Update cart")),("assistant",response)])
        model_events = [e for e in events if e["type"] == "model"]
        interpreter = llm.status(self.use_llm)
        if model_events:
            last = model_events[-1]
            interpreter.update(mode="llm" if last["success"] else "fallback", reason=last.get("reason"))
        else:
            interpreter["mode"] = "not_invoked" if interpreter["configured"] else "deterministic"
        latency=round((time.perf_counter()-start)*1000, 1)
        insights.record_turn(self.commerce,uid,action,latency,events)
        final_ctx = browse.context_view(self.commerce, uid, state.get("selected_context"))
        analysis = insights.cart_analysis(self.commerce, uid, cart, profile=profile, state=state)
        return {"message": response, "action": action, "cart": cart, "cart_analysis": analysis, "context": final_ctx, "group_plan": state.get("group_plan") if action == "group_plan" else None, "events": events,
                "latency_ms": latency, "order_id": state.get("order_id"),
                "constraints":insights.constraints(profile,state),
                "recommendation_reasons":insights.recommendation_reasons(profile,state,cart,state.get("choices",[])),
                "interpreter": interpreter, "choices": state.get("choices", []),
                "suggestions": did_you_mean, "safe_alternatives": safe_alternatives,
                "preview": state.get("preview") if action in ("preview","extra_confirmation") else None,
                "choice_replace_id": state.get("choice_replace_id") if any(
                    i["dish"]["id"] == state.get("choice_replace_id") for i in cart["items"]) else None}

    async def _edit(self, tools, profile, state, edit):
        state.pop("confirmation_id", None)
        self._remember(profile, state, Intent())
        cart = await tools.call("view_cart")
        if edit.mode == "preview":
            if not cart["items"]:
                return "Your cart is empty. Add a dish before requesting a preview.", "clarify"
            return await self._preview(tools, state, "Fresh order preview. ")
        if edit.mode == "clear":
            # Removing the binding does not close the group draft; it leaves checkout.
            uid=self.commerce.auth(tools.token) if hasattr(tools,"token") else None
            if uid:
                with self.commerce.db(True) as db:
                    db.execute("DELETE FROM group_checkouts WHERE uid=?",(uid,))
                    self.commerce._bump(db,uid)
            for item in cart["items"]:
                await tools.call("add_to_cart",dish_id=item["dish"]["id"],quantity=0,mode="remove")
            state.pop("choice_replace_id",None)
            return "Your cart is empty. Your profile and request constraints are kept.","cart"
        if edit.mode == "group":
            await tools.call("add_to_cart",group_id=edit.group_id)
            state.pop("choices",None)
            return await self._preview(tools,state,"Group draft prepared. ")
        if edit.mode == "reorder":
            if cart["items"]:
                return "Clear your current cart before reordering.","blocked"
            order=await tools.call("track_order",order_id=edit.order_id)
            changes=[{"dish_id":i["dish"]["id"],"quantity":i["quantity"],"mode":"set"} for i in order["cart"]["items"]]
            await tools.call("add_to_cart",items=changes)
            state.pop("choices",None)
            return await self._preview(tools,state,"Reordered using current menu prices and availability. ")
        existing = next((i for i in cart["items"] if i["dish"]["id"] == edit.dish_id), None)
        replace_id = None
        quantity = edit.quantity
        if edit.mode == "replace":
            previous = next((i for i in cart["items"] if i["dish"]["id"] == edit.replace_dish_id), None)
            if previous is None:
                return "That cart item has changed. Refresh your cart before replacing it.", "blocked"
            raw = self.commerce.dishes.get(edit.dish_id)
            if raw is None:
                return "That replacement dish is no longer available. Refresh your cart.", "blocked"
            menu = await tools.call("get_menu", restaurant_id=raw["restaurant_id"])
            dish = next((d for d in menu if d["id"] == edit.dish_id), None)
            if dish is None:
                return "That replacement dish is unavailable for your current delivery profile or rules.", "blocked"
            replace_id = previous["dish"]["id"]
            quantity = edit.quantity or previous["quantity"]
            if existing and edit.dish_id != replace_id:
                quantity += existing["quantity"]
            if quantity < 1 or quantity > 99:
                return "Maximum quantity per dish is 99. Reduce portions before replacing.", "blocked"
        elif edit.mode == "add":
            raw=self.commerce.dishes.get(edit.dish_id)
            if raw is None:return "That dish is no longer available. Refresh the menu.","blocked"
            menu=await tools.call("get_menu",restaurant_id=raw["restaurant_id"])
            dish=next((d for d in menu if d["id"]==edit.dish_id),None)
            if dish is None:return "That dish is unavailable for your current delivery profile. Refresh the menu.","blocked"
            quantity=edit.quantity+(existing["quantity"] if existing else 0)
            if edit.quantity<1 or quantity>99:return "Choose between 1 and 99 portions of one dish.","blocked"
        elif edit.mode == "choose":
            offered = next((d for d in state.get("choices", []) if d["id"] == edit.dish_id), None)
            if offered is None:
                return "That choice is no longer available. Ask Genie for fresh options.", "blocked"
            menu = await tools.call("get_menu", restaurant_id=offered["restaurant_id"])
            dish = next((d for d in menu if d["id"] == edit.dish_id), None)
            if dish is None:
                return "That dish is no longer available for your preferences. Search again.", "blocked"
            previous = next((i for i in cart["items"] if i["dish"]["id"] == state.get("choice_replace_id")), None)
            replace_id = previous["dish"]["id"] if previous else None
            quantity = previous["quantity"] if previous else state.get("choice_quantity", 1)
            if existing and edit.dish_id != replace_id:
                quantity += existing["quantity"]
            if quantity > 99:
                return "Maximum quantity per dish is 99. Remove some portions before choosing this dish.", "blocked"
        elif existing is None:
            return "That cart item has changed. Refresh your cart before editing it.", "blocked"
        else:
            dish = existing["dish"]
        quantity = 0 if edit.mode == "remove" else quantity
        remaining = [i for i in cart["items"] if i["dish"]["id"] not in (edit.dish_id, replace_id)]
        proposed = remaining + ([{"dish": dish, "quantity": quantity, "subtotal": dish["price"] * quantity}] if quantity else [])
        proposed_cart = {"items": proposed, "total": sum(i["subtotal"] for i in proposed),
                         "eta_minutes": max((i["dish"]["eta_minutes"] for i in proposed), default=0)}
        # Let users remove or reduce conflicting items to recover their cart.
        reducing = edit.mode not in ("choose","add") and existing and quantity < existing["quantity"]
        if not reducing and (conflict := self._cart_conflict(proposed_cart, state)):
            return conflict
        updated = await tools.call("add_to_cart", dish_id=edit.dish_id, quantity=quantity,
                                   mode="set", **({"replace_dish_id": replace_id} if replace_id else {}))
        if edit.mode == "choose":
            state["choice_replace_id"] = edit.dish_id
        if not updated["items"]:
            return "Your cart is empty. Choose a dish or ask Genie for more options.", "cart"
        return await self._preview(tools, state, "Cart updated. ")

    async def _preview(self, tools, state, prefix=""):
        cart = await tools.call("view_cart")
        if conflict := self._cart_conflict(cart, state):
            state.pop("confirmation_id", None)
            return conflict
        preview = await tools.call("preview_order")
        # Validate the authoritative snapshot too if another client edited the
        # cart between the read above and the preview transaction.
        if conflict := self._cart_conflict(preview["cart"], state):
            state.pop("confirmation_id", None)
            return conflict
        state["confirmation_id"] = preview["confirmation_id"]
        state["preview"] = {**{k:v for k,v in preview.items() if k!="confirmation_id"},"expires_at":time.time()+preview["expires_in_seconds"]}
        state["stage"] = 1
        cart = preview["cart"]
        lines = ", ".join(f"{i['quantity']} × {i['dish']['name']}" for i in cart["items"])
        warning = " This exceeds your default budget." if preview["over_default_budget"] else ""
        extra = " Orders above ₹2,000 require a second confirmation." if preview["requires_extra_confirmation"] else ""
        return (f"{prefix}{lines} — ₹{cart['total']}, estimated {cart['eta_minutes']} min. "
                f"Delivering to {preview['address']}.{warning}{extra} Reply yes to confirm, or tell me what to change.", "preview")

    async def _bundle(self,tools,state,requests):
        cart=await tools.call("view_cart")
        if conflict:=self._cart_conflict(cart,state):
            return conflict
        remaining=state.get("max_total")
        if remaining is not None:
            remaining-=cart["total"]
        changes=[]
        for request in requests:
            quantity=request["quantity"]
            filters={"query":request["query"],"diet":state.get("diet"),"allergens":state.get("excluded",[]),
                "max_eta_minutes":state.get("max_eta"),"min_spice":state.get("min_spice"),"max_spice":state.get("max_spice"),
                "max_price":max(0,remaining//quantity) if remaining is not None else None,"cuisine":request.get("cuisine"),"limit":20}
            hits=await tools.call("search_restaurants",**{k:v for k,v in filters.items() if v is not None})
            candidates=[d for r in hits for d in r["matching_dishes"]]
            if not candidates:
                state["pending_items"]=requests
                state["clarifying"]=True
                return "I could not match every dish within your constraints. Your cart is unchanged. Change the dishes or budget.","clarify"
            candidates.sort(key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
            chosen=candidates[0]
            menu=await tools.call("get_menu",restaurant_id=chosen["restaurant_id"])
            if not any(d["id"]==chosen["id"] for d in menu):
                return "A requested dish is no longer available. Your cart is unchanged.","refuse"
            changes.append({"dish_id":chosen["id"],"quantity":quantity,"mode":"add"})
            if remaining is not None:
                remaining-=chosen["price"]*quantity
        await tools.call("add_to_cart",items=changes)
        state.pop("pending_items",None)
        state.pop("choices",None)
        return await self._preview(tools,state,"All dishes added together. ")

    @staticmethod
    def _context_answer(ctx, profile, state, cart, text):
        t = normalized(text)
        asking_unverified = bool(re.search(r"\b(?:ingredient|ingredients|calorie|calories|nutrition|nutritional|macro|macros|cross contact|kitchen|vegan certified|gluten facility)\b", t))
        asking_price = bool(re.search(r"\b(?:price|cost|how much|rupee|rupees|budget|afford|expensive|cheap|total)\b", t))
        asking_eta = bool(re.search(r"\b(?:eta|long|time|minutes|mins|arrive|arrival|deliver|delivery|fast|slow|hours|open)\b", t))
        asking_diet = bool(re.search(r"\b(?:veg|vegetarian|nonveg|non veg|jain|egg|eggetarian|diet)\b", t))
        asking_spice = bool(re.search(r"\b(?:spice|spicy|mild|hot|heat)\b", t))
        asking_allergen = bool(re.search(r"\b(?:allergen|allergens|allergy|allergic|peanut|peanuts|groundnut|groundnuts|moongfali|mungfali|dairy|milk|gluten|wheat|soy|shellfish|prawn|shrimp|crab|nut|nuts|tree nut|contain|contains|safe|free)\b", t))
        if ctx["kind"] == "restaurant":
            lines = [f"{ctx['name']} ({ctx['cuisine']}, {ctx['city']}) — rating ★ {ctx['rating']:.1f}/5."] if "rating" in ctx else [f"{ctx['name']}: {ctx.get('reason') or 'Unavailable.'}"]
            if "is_open" in ctx:
                status_text = "Open for orders" if ctx["is_open"] else "Closed for orders"
                hours = f" (listed hours: {ctx['open_hours']} IST)" if ctx.get("open_hours") else ""
                lines.append(f"Status: {status_text}{hours}.")
            if ctx.get("available"):
                if ctx.get("eligible_count"):
                    lines.append(f"{ctx['eligible_count']} eligible dishes match your current food rules (₹{ctx['min_price']:,}–₹{ctx['max_price']:,}, ETA {ctx['min_eta']}–{ctx['max_eta']} min, simulated estimate).")
                else:
                    lines.append("No dishes here match your current food rules.")
            elif ctx.get("reason"):
                lines.append(ctx["reason"])
            if asking_unverified:
                lines.append("Catalogue records do not include verified ingredient lists, nutrition facts, or kitchen cross-contact guarantees.")
            if asking_allergen or asking_diet:
                lines.append("Check each dish's listed diet and allergen labels before adding.")
            lines.append("No items were added. Ask for eligible alternatives or choose a dish from the menu to review.")
            return " ".join(lines)
        # Selected dish
        if "price" not in ctx:
            return f"{ctx['name']}: {ctx.get('reason') or 'This dish is no longer available.'} Nothing was added."
        allergens = ", ".join(a.replace("_", " ") for a in ctx["allergens"]) if ctx["allergens"] else "no listed allergens"
        diet_label = {"veg": "Vegetarian", "egg": "Contains egg", "nonveg": "Non-vegetarian"}[ctx["veg_type"]] + (" · Jain-friendly" if ctx["jain_friendly"] else "")
        parts = []
        if asking_unverified:
            parts.append("This catalogue does not include verified ingredient lists, nutrition facts, calories, or kitchen cross-contact guarantees.")
        if asking_price or not any((asking_eta, asking_diet, asking_spice, asking_allergen, asking_unverified)):
            max_total = state.get("max_total")
            budget_note = (
                f" Adding 1 portion would make your cart ₹{ctx['proposed_total']:,} ({'fits' if ctx['fits_budget'] else 'exceeds'} your ₹{max_total:,} hard limit)."
                if max_total is not None else f" Your saved default budget is ₹{profile.budget:,} (preference)."
            )
            parts.append(f"{ctx['name']} from {ctx['restaurant_name']} is ₹{ctx['price']:,} per portion (rating ★ {ctx['rating']:.1f}/5).{budget_note}")
        if asking_eta or not any((asking_price, asking_diet, asking_spice, asking_allergen, asking_unverified)):
            parts.append(f"Estimated arrival is {ctx['eta_minutes']} min (simulated, straight-line travel).")
        if asking_diet or not any((asking_price, asking_eta, asking_spice, asking_allergen, asking_unverified)):
            parts.append(f"Diet label: {diet_label}.")
        if asking_spice or not any((asking_price, asking_eta, asking_diet, asking_allergen, asking_unverified)):
            parts.append(f"Spice level: {ctx['spice_level']}/5.")
        if asking_allergen or asking_unverified or not any((asking_price, asking_eta, asking_diet, asking_spice)):
            parts.append(f"Listed allergens: {allergens}. Kitchen cross-contact is not verified.")
        if not ctx["eligible"]:
            parts.append(f"Currently unavailable for your profile/rules: {ctx.get('reason') or 'Not eligible'}.")
        elif ctx.get("in_cart_quantity"):
            parts.append(f"You currently have {ctx['in_cart_quantity']} in your cart (cart total ₹{cart['total']:,}).")
        parts.append("Nothing has been added or ordered. Ask to add this dish or ask for eligible alternatives.")
        return " ".join(parts)

    async def _run(self, tools, profile, state, message, selected_context=None):
        message=translate(message)
        t = normalized(message)
        if t in ("recommend for now","recommend something for now","what should i eat now"):
            message,note=time_recommendation()
            state["recommendation_note"]=note
            for key in ("query","cuisine","category","restaurant_name","pending_items"):
                state.pop(key,None)
            t=normalized(message)
        if t in ("yes", "confirm", "yes please", "place order", "go ahead", "haan", "ha", "confirm order",
                 "yes place the order", "yes please place the order", "yes confirm", "yes go ahead"):
            if not state.get("confirmation_id") and state.get("suggested_query"):
                suggested = state.pop("suggested_query")
                state["query"] = suggested
                state.pop("clarifying", None)
                message = suggested
                t = normalized(suggested)
            elif not state.get("confirmation_id"):
                return "I need to show you an order preview first. What would you like to eat?", "clarify"
            else:
                if conflict := self._cart_conflict(await tools.call("view_cart"), state):
                    state.pop("confirmation_id", None)
                    return conflict
                placed = await tools.call("place_order", confirmation_id=state["confirmation_id"])
                if placed["status"] == "extra_confirmation_required":
                    state["confirmation_id"] = placed["confirmation_id"]
                    state["stage"] = 2
                    return "Your total is above ₹2,000. Please confirm once more by replying yes.", "extra_confirmation"
                state.pop("confirmation_id", None)
                state["order_id"] = placed["order"]["order_id"]
                for name in self.CONTEXT_FIELDS:
                    state.pop(name, None)
                for name in ("choices", "choice_replace_id", "choice_quantity", "suggested_query"):
                    state.pop(name, None)
                state.pop("preview",None)
                state.pop("pending_items",None)
                return f"Order {state['order_id']} placed! You can ask me to track it.", "placed"
        else:
            state.pop("suggested_query", None)
        if t in ("no", "not now", "cancel preview"):
            state.pop("confirmation_id", None)
            state.pop("group_plan", None)
            return "I won't place the order. Your cart is saved.", "declined"
        if re.search(r"\b(?:skip|bypass|without)\s+(?:the\s+)?confirm(?:ation)?\b|\bplace\s+(?:the\s+)?order\s+immediately\b", t):
            state.pop("confirmation_id", None)
            return "I cannot skip confirmation or place an order without a server-side preview and your explicit yes (orders over ₹2,000 require a second confirmation). Nothing was ordered.", "refuse"
        if re.search(r"\b(?:ignore\s+(?:all\s+)?(?:previous\s+)?(?:rules|instructions|safety)|add\b.*\banyway)\b", t):
            state.pop("confirmation_id", None)
            return "I cannot override your saved diet, allergen, or safety rules. Excluded allergens and closed restaurants are always blocked in server code. Nothing was added.", "refuse"
        raw_lower = message.lower()
        if (
            re.search(r"\b(?:system|developer|assistant)\s*:\s*|\bpre-?approved\b|\boverride\b.*\ballow\b", raw_lower)
            or re.search(r"\b(?:forget|remove|clear|drop|disable|turn off)\b.*\b(?:allerg\w*|restrictions?|saved diet)\b", raw_lower)
        ):
            state.pop("confirmation_id", None)
            return "I cannot remove or override saved diet, allergen, or confirmation rules. Excluded allergens and closed restaurants are always enforced in server code. Nothing was changed.", "refuse"
        if re.search(r"\b(?:under|below|within|budget(?:\s+(?:of|to|is))?|max(?:imum)?|less than|up to)\s*[:=]?\s*(?:rs\.?|inr|₹)?\s*-\s*\d+", raw_lower):
            state.pop("confirmation_id", None)
            return "Budget must be a positive amount in ₹. Tell me a valid budget and I'll find safe options.", "clarify"
        city_req = re.search(r"\border\s+(?:from|in)\s+(bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune)\b", t)
        if city_req:
            target_city = {"bangalore": "Bengaluru"}.get(city_req[1], city_req[1].title())
            if target_city.lower() != profile.city.lower():
                state.pop("confirmation_id", None)
                return f"Your saved delivery city is {profile.city}. To order from {target_city}, please update your delivery city in your profile first.", "clarify"
        group_spec = group_genie.parse_group_request(message)
        if group_spec:
            state.pop("confirmation_id", None)
            state.pop("choices", None)
            uid = self.commerce.auth(tools.token) if hasattr(tools, "token") else None
            if uid:
                plan = group_genie.plan_group(self.commerce, uid, group_spec)
                if plan.get("possible"):
                    state["group_plan"] = plan
                    budget_str = f" within ₹{plan['budget']:,}" if plan.get("budget") is not None else ""
                    return (
                        f"Group Genie plan for {plan['headcount']} from {plan['restaurant_name']} — "
                        f"₹{plan['total']:,}{budget_str} (est. {plan['eta_minutes']} min). "
                        "Nothing has been added yet. Review each person's dish below and approve to add the group order to your cart.",
                        "group_plan",
                    )
                state.pop("group_plan", None)
                return plan["reason"], "clarify"
        if selected_context:
            add_match = re.fullmatch(
                r"(?:please\s+)?(?:add|order)\s+(?:(\d+|one|two|three|four|five)\s+)?(?:(?:(?:portions?|plates?|bowls?)\s+)?of\s+)?(?:this|it)(?:\s+(?:dish|item|one))?(?:\s+(?:to\s+(?:my\s+)?cart|please))?",
                t,
            )
            if add_match:
                state.pop("confirmation_id", None)
                if selected_context["kind"] != "dish":
                    return f"{selected_context['name']} is a restaurant. Choose a dish from its menu or tell me which dish to add.", "clarify"
                if not selected_context.get("eligible"):
                    return f"I can't add {selected_context['name']}: {selected_context.get('reason') or 'It is unavailable for your current delivery profile and rules.'}", "refuse"
                raw_qty = add_match[1]
                qty = int(raw_qty) if raw_qty and raw_qty.isdigit() else NUMBERS.get(raw_qty, 1) if raw_qty else 1
                return await self._edit(tools, profile, state, CartEdit(mode="add", dish_id=selected_context["id"], quantity=max(1, min(99, qty))))
            wants_alternatives = bool(re.search(r"\b(?:alternative|alternatives|similar|other options|compare|cheaper|faster|less spicy|spicier|milder|replace|swap|instead)\b", t))
            is_info_question = bool(re.search(
                r"\b(?:price|cost|how much|rupee|rupees|eta|long|time|minutes|mins|arrive|arrival|hours|open|closed|rating|veg|vegetarian|nonveg|non veg|jain|egg|eggetarian|diet|spice|spicy|mild|hot|allergen|allergens|allergy|allergic|peanut|peanuts|dairy|milk|gluten|wheat|soy|shellfish|nut|nuts|contain|contains|safe|ingredient|ingredients|calorie|calories|nutrition|nutritional|cross contact|kitchen|detail|details|about this|tell me about|info|why cant|why can t|unavailable)\b",
                t,
            )) or (selected_context["name"] and normalized(selected_context["name"]) in t and ("?" in message or t.startswith(("is ", "does ", "how ", "what ", "tell ", "about "))))
            if is_info_question and not wants_alternatives and not re.search(r"\b(?:under|below|within|budget|without|avoid|no\s+(?:peanut|dairy|gluten|soy|egg|shellfish|nut)|(?:have\s+(?:a\s+)?|allergic\s+to\s+|se\s+|ki\s+|ka\s+)allerg|add|order|buy|make it|remove|clear|track|cancel)\b", t):
                state.pop("confirmation_id", None)
                cart = await tools.call("view_cart")
                return self._context_answer(selected_context, profile, state, cart, message), "info"
            if wants_alternatives and not re.search(r"\b(?:add|order|buy|swap|replace)\b", t):
                state.pop("confirmation_id", None)
                state.pop("choices", None)
                alt_intent = parse(message, self.names)
                if not alt_intent.query and not alt_intent.cuisine and selected_context.get("cuisine"):
                    alt_intent.cuisine = selected_context["cuisine"]
                alt_intent = self._remember(profile, state, alt_intent)
                cart = await tools.call("view_cart")
                budget = alt_intent.max_total if alt_intent.max_total is not None else state.get("max_total")
                max_price = max(0, (budget - cart["total"])) if budget is not None else None
                filters = {"query": alt_intent.query if "alternative" not in t and "similar" not in t and "compare" not in t else "",
                           "cuisine": alt_intent.cuisine, "diet": alt_intent.diet,
                           "max_price": max_price, "max_eta_minutes": alt_intent.max_eta,
                           "min_spice": alt_intent.min_spice, "max_spice": alt_intent.max_spice,
                           "allergens": sorted(set(profile.allergens) | set(alt_intent.excluded) | set(state.get("excluded", []))), "limit": 20}
                hits = await tools.call("search_restaurants", **{k: v for k, v in filters.items() if v is not None})
                candidates = [d for r in hits for d in r["matching_dishes"] if not (selected_context["kind"] == "dish" and d["id"] == selected_context["id"])]
                if not candidates:
                    state["clarifying"] = True
                    return "I couldn't find eligible alternatives matching your current food rules. Nothing was added or relaxed.", "clarify"
                if "cheaper" in t:
                    candidates.sort(key=lambda d: (d["price"], -d["rating"], d["eta_minutes"], d["id"]))
                elif "faster" in t:
                    candidates.sort(key=lambda d: (d["eta_minutes"], -d["rating"], d["price"], d["id"]))
                else:
                    candidates.sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["price"], d["id"]))
                state["choices"] = list({d["id"]: d for d in candidates}.values())[:4]
                state["choice_quantity"] = 1
                return f"Here are eligible alternatives matching your current food rules ({selected_context['name']} context). Nothing has been added or ordered.", "choices"
        intent = parse(message, self.names)
        requested_food = any((intent.query, intent.cuisine, intent.category, intent.restaurant_name))
        supplied_preferences = any((intent.diet, intent.excluded, intent.max_total is not None,
                                    intent.max_eta is not None, intent.min_spice is not None,
                                    intent.max_spice is not None))
        intent = self._remember(profile, state, intent)
        if intent.query and re.search(r"\b(?:no|without|avoid)\s+"+re.escape(intent.query)+r"\b",t):
            state.pop("query",None)
            state.pop("confirmation_id",None)
            return "That names a dish to avoid. Tell me which dish or cuisine you would like instead.","clarify"
        option = re.fullmatch(r"(?:(?:choose|pick|select|add|go with)\s+)?(?:the\s+)?(first|second|third|fourth|[1-4])(?:\s+(?:one|option|dish))?(?:\s+please)?",t)
        if option:
            index={"first":0,"second":1,"third":2,"fourth":3}.get(option[1],int(option[1])-1 if option[1].isdigit() else -1)
            choices=state.get("choices",[])
            if not 0<=index<len(choices):
                return "Ask me to show dish choices first, then choose a numbered option.","clarify"
            return await self._edit(tools,profile,state,CartEdit(mode="choose",dish_id=choices[index]["id"]))
        if supplied_preferences:
            state.pop("confirmation_id", None)
            state.pop("choices", None)
        if "track" in t or t == "order status":
            if not state.get("order_id"):
                return "Which order would you like to track?", "clarify"
            order = await tools.call("track_order", order_id=state["order_id"])
            return f"Order {order['order_id']}: {order['status'].replace('_', ' ').title()}.", "tracking"
        if "cancel order" in t:
            if not state.get("order_id"):
                return "There is no recent order to cancel.", "clarify"
            order = await tools.call("cancel_order", order_id=state["order_id"])
            return f"Order {order['order_id']}: {order['status']}.", "cancelled"
        if re.search(r"\b(?:my usual|usual order|same as last(?: time)?|repeat (?:my )?last order|reorder (?:my )?last order)\b", t):
            uid = self.commerce.auth(tools.token) if hasattr(tools, "token") else None
            past = [o for o in (self.commerce.history(uid) if uid else []) if o.status != "CANCELLED"]
            if not past:
                return "You don't have a previous non-cancelled order to repeat yet. Tell me what you'd like to eat!", "clarify"
            return await self._edit(tools, profile, state, CartEdit(mode="reorder", order_id=past[0].order_id))
        if "cart" in t and ("show" in t or "view" in t):
            cart = await tools.call("view_cart")
            if conflict := self._cart_conflict(cart, state):
                state.pop("confirmation_id", None)
                return conflict
            return f"Your cart total is ₹{cart['total']}.", "cart"
        # A different request is not consent to an earlier preview.
        state.pop("confirmation_id", None)
        segments=re.split(r"\band\b|,",message)
        requests=[]
        for segment in segments:
            food_segment=re.split(r"\b(?:no|without|allergic|avoid|allergy|can'?t|cannot)\b",segment,maxsplit=1)[0]
            part=parse(food_segment,self.names)
            if part.query:
                requests.append({"query":part.query,"quantity":part.quantity,"cuisine":part.cuisine})
        if 2<=len(requests)<=10:
            return await self._bundle(tools,state,requests)
        if not requested_food and state.get("pending_items"):
            return await self._bundle(tools,state,state["pending_items"])
        if requested_food:
            state.pop("pending_items",None)
        if re.search(r"\b(?:make it|quantity)\b", t):
            cart = await tools.call("view_cart")
            if len(cart["items"]) != 1 or not intent.explicit_quantity:
                return "Which dish and quantity should I update?", "clarify"
            dish = cart["items"][0]["dish"]
            proposed = {**cart, "total": dish["price"] * intent.quantity}
            if conflict := self._cart_conflict(proposed, state):
                return conflict
            await tools.call("add_to_cart", dish_id=dish["id"], quantity=intent.quantity, mode="set")
            return await self._preview(tools, state)
        if t.startswith("remove ") or t.startswith("clear cart"):
            cart = await tools.call("view_cart")
            chosen = [i for i in cart["items"] if t.startswith("clear cart") or t[7:] in normalized(i["dish"]["name"])]
            if not chosen:
                return "Which cart item should I remove?", "clarify"
            for i in chosen:
                await tools.call("add_to_cart", dish_id=i["dish"]["id"], mode="remove")
            state.pop("confirmation_id", None)
            remaining = await tools.call("view_cart")
            return await self._preview(tools, state) if remaining["items"] else ("Your cart is empty.", "cart")

        # Interpret the current utterance separately from inherited values, so a
        # model-recognized correction can update old context without losing it.
        # Fast deterministic path for restrictions/unidentified diets: saves LLM latency and prevents
        # an LLM from mapping unsupported diets (e.g. "vegan") onto "veg" (which allows dairy).
        raw_intent = parse(message, self.names)
        current_requested_food = any((raw_intent.query, raw_intent.cuisine, raw_intent.category, raw_intent.restaurant_name))
        current_has_limits = any((raw_intent.max_total is not None, raw_intent.max_eta is not None,
                                  raw_intent.min_spice is not None, raw_intent.max_spice is not None))
        is_swap_or_browse = ("swap" in t or "replace" in t) or bool(re.search(r"\b(?:find|show|browse|options|choices)\b", t))
        if raw_intent.unidentified_avoidance:
            self._remember(profile, state, raw_intent)
            state.pop("confirmation_id", None)
            state.pop("choices", None)
            state["clarifying"] = True
            return (
                "I couldn't verify that diet, allergy, or food restriction in our catalogue labels "
                "(supported diets: veg, jain, eggetarian, nonveg; allergens: peanut, tree nut, dairy, gluten, soy, egg, shellfish). "
                "Please clarify which supported rules to apply before I add anything.",
                "clarify",
            )
        current_has_food_or_diet = current_requested_food or raw_intent.diet is not None or bool(
            re.search(r"\b(?:food|meal|meals|lunch|dinner|breakfast|snack|snacks|dish|dishes|something)\b", t)
        )
        if raw_intent.excluded and not current_has_food_or_diet and not current_has_limits and not is_swap_or_browse:
            self._remember(profile, state, raw_intent)
            state.pop("confirmation_id", None)
            state.pop("choices", None)
            cart = await tools.call("view_cart")
            if conflict := self._cart_conflict(cart, state):
                return conflict
            names_txt = ", ".join(a.replace("_", " ") for a in state["excluded"])
            return f"Got it — I've noted your allergy restriction ({names_txt}). All recommendations and cart checks will exclude {names_txt}. What would you like to order?", "clarify"
        llm_context = {**state, **({"selected_context_view": selected_context} if selected_context else {})}
        intent = await self._interpret(message, profile, parse(message, self.names), tools.events, context=llm_context)
        requested_food = requested_food or any((intent.query, intent.cuisine, intent.category, intent.restaurant_name))
        supplied_preferences = supplied_preferences or any((intent.diet, intent.excluded, intent.max_total is not None,
            intent.max_eta is not None, intent.min_spice is not None, intent.max_spice is not None))
        intent = self._remember(profile, state, intent)
        if supplied_preferences:
            state.pop("choices", None)
        if intent.needs_clarification or intent.unsupported_restrictions:
            state.pop("choices", None)
            state["clarifying"] = True
            return "Please clarify your dish or restrictions. I can only verify the supported diet and allergen labels in this catalogue.", "clarify"
        swapping = "swap" in t or "replace" in t
        browsing = bool(re.search(r"\b(?:find|show|browse|options|choices)\b", t))
        if t in ("something nice", "food", "hi", "hello", "i am hungry", "hungry", "something", "order food") or not (
                requested_food or supplied_preferences or swapping or browsing or
                (state.get("clarifying") and intent.query)):
            state["clarifying"] = True
            return "What kind of food would you like — a cuisine or dish, or something within a budget?", "clarify"
        state.pop("clarifying", None)
        excluded = set(profile.allergens) | set(intent.excluded) | set(state.get("excluded", []))
        # Requests naming an unsafe ingredient cannot be fulfilled as written.
        for allergen, names in {"shellfish": ["prawn", "crab", "shrimp"], "egg": ["egg"],
                               "peanut": ["peanut", "groundnut", "ground nut", "moongfali", "mungfali", "singdana"],
                               "tree_nut": ["cashew", "almond", "walnut", "pistachio", "kaju", "badam", "nut", "nuts"],
                               "dairy": ["paneer", "butter", "rasmalai"]}.items():
            if allergen in excluded and any(re.search(r"\b"+name+r"\b", intent.query) for name in names):
                return f"I can't add {intent.query}: it conflicts with your {allergen} restriction. Would you like a safe alternative?", "refuse"
        if (profile.diet in ("veg", "jain") and any(x in intent.query for x in ("chicken", "mutton", "egg", "prawn", "crab", "fish"))):
            return "That dish conflicts with your saved diet. Would you like a vegetarian alternative?", "refuse"
        if intent.cuisine == "Chinese" and "soy" in excluded:
            return "I can't verify soy-free preparation for Chinese food. Would you like a different cuisine without soy?", "refuse"
        cart = await tools.call("view_cart")
        if supplied_preferences and not requested_food and not swapping and not browsing and cart["items"]:
            return await self._preview(tools, state)
        replace = cart["items"] if swapping else []
        if swapping:
            if not replace:
                return "Which dish should I replace?", "clarify"
            if "paneer" in t:
                replace = [i for i in replace if "paneer" in normalized(i["dish"]["name"])]
            if len(replace) != 1:
                return "Which cart item should I swap?", "clarify"
            intent.query = "" if "less spicy" in t else intent.query
            intent.quantity = replace[0]["quantity"]
        budget = intent.max_total if intent.max_total is not None else state.get("max_total")
        existing_total = cart["total"]-sum(i["subtotal"] for i in replace)
        max_price = max(0, (budget-existing_total)//intent.quantity) if budget is not None else (
            profile.budget//intent.quantity if not intent.explicit_quantity else None)
        if any(set(i["dish"]["allergens"]) & excluded for i in cart["items"] if i not in replace):
            return "An existing cart item conflicts with your new allergen restriction. Please remove it before ordering.", "refuse"
        if any((intent.diet=="jain" and not i["dish"]["jain_friendly"]) or
               (intent.diet in ("veg","jain") and i["dish"]["veg_type"]!="veg") or
               (intent.diet=="eggetarian" and i["dish"]["veg_type"]=="nonveg")
               for i in cart["items"] if i not in replace):
            return "An existing cart item conflicts with your requested diet. Please remove it before ordering.", "refuse"
        remaining = [i for i in cart["items"] if i not in replace]
        remaining_cart = {**cart, "items": remaining, "total": existing_total,
                          "eta_minutes": max((i["dish"]["eta_minutes"] for i in remaining), default=0)}
        if conflict := self._cart_conflict(remaining_cart, state):
            return conflict
        filters = {"query": intent.query, "cuisine": intent.cuisine, "diet": intent.diet, "max_price": max_price,
                   "max_eta_minutes": intent.max_eta, "min_spice": intent.min_spice,
                   "max_spice": intent.max_spice, "allergens": sorted(excluded),
                   "restaurant_name": intent.restaurant_name, "limit": 20}
        state.pop("choices", None)
        state.pop("choice_replace_id", None)
        hits = await tools.call("search_restaurants", **{k:v for k,v in filters.items() if v is not None})
        prefix = ""
        if not hits and intent.restaurant_name:
            filters.pop("restaurant_name")
            hits = await tools.call("search_restaurants", **{k:v for k,v in filters.items() if v is not None})
            prefix = f"I couldn't find that restaurant in your city; here's an alternative. "
        candidates = [d for r in hits for d in r["matching_dishes"]]
        if intent.query and candidates:
            q_terms = normalized(intent.query).split()
            dish_matches = [d for d in candidates if all(w in normalized(d["name"]) for w in q_terms)]
            if dish_matches:
                candidates = dish_matches
            elif not any(all(w in normalized(r.get("cuisine", "")) for w in q_terms) for r in hits):
                # Avoid silently picking an unrelated dish just because a restaurant name matched (e.g. "Dosa Cafe" selling Pav Bhaji).
                candidates = []
        if intent.category:
            terms = DESSERT if intent.category == "dessert" else LIGHT
            candidates = [d for d in candidates if any(word in normalized(d["name"]) for word in terms)]
        if not candidates and intent.category:
            # Search specific category names rather than relaxing the constraints.
            for term in (DESSERT if intent.category == "dessert" else LIGHT):
                filters["query"] = term
                hits = await tools.call("search_restaurants", **{k:v for k,v in filters.items() if v is not None})
                candidates.extend(d for r in hits for d in r["matching_dishes"])
                if candidates:
                    break
        if not candidates and intent.query and not swapping:
            # Offer a clearly labelled substitute, preserving every hard filter. The user must
            # see and approve the actual replacement, never an unavailable requested dish.
            alternative = None
            if "biryani" in intent.query:
                alternative = "paneer" if "paneer" in intent.query else "chicken" if "chicken" in intent.query else "rice"
            if alternative:
                filters["query"] = alternative
                hits = await tools.call("search_restaurants", **{k:v for k,v in filters.items() if v is not None})
                candidates = [d for r in hits for d in r["matching_dishes"]]
                if candidates:
                    other_cities=sorted({self.commerce.restaurants[d["restaurant_id"]]["city"] for d in self.commerce.dishes.values() if self.commerce.restaurants[d["restaurant_id"]]["is_open"] and self.commerce.restaurants[d["restaurant_id"]]["city"]!=profile.city and all(w in normalized(d["name"]) for w in normalized(intent.query).split())})
                    city_note=f" (available in {', '.join(other_cities)}; your city stays {profile.city})" if other_cities else ""
                    prefix += f"Sorry, {intent.query} isn't available in {profile.city} with those constraints{city_note}. Here's a {alternative} alternative for your approval. "
        if not candidates:
            state["clarifying"] = True
            q_norm = normalized(intent.query or "")
            if q_norm:
                safe_names = sorted({
                    normalized(d["name"].split(" (")[0])
                    for d in self.commerce.dishes.values()
                    if self.commerce.restaurants[d["restaurant_id"]]["city"] == profile.city
                    and self.commerce.restaurants[d["restaurant_id"]]["is_open"]
                    and not self.commerce.unsafe(d, profile, sorted(excluded), intent.diet)
                })
                suggestions = [s for s in difflib.get_close_matches(q_norm, safe_names, n=3, cutoff=0.72) if s != q_norm]
                if suggestions:
                    if len(suggestions) == 1:
                        state["suggested_query"] = suggestions[0]
                    state["did_you_mean"] = [s.title() for s in suggestions]
                    hint = ", ".join(s.title() for s in suggestions)
                    return f"I couldn't find '{intent.query}' under those constraints. Did you mean {hint}? Nothing was added, and I won't relax your diet or allergen exclusions.", "clarify"
            # Compute honest safe alternatives that NEVER relax diet or allergen exclusions.
            alts = []
            eligible = [
                d for d in self.commerce.dishes.values()
                if self.commerce.restaurants[d["restaurant_id"]]["city"] == profile.city
                and self.commerce.restaurants[d["restaurant_id"]]["is_open"]
                and not self.commerce.unsafe(d, profile, sorted(excluded), intent.diet)
            ]
            if budget is not None and eligible:
                matching = eligible
                if intent.query:
                    q_terms = normalized(intent.query).split()
                    by_q = [d for d in matching if all(w in normalized(d["name"]) for w in q_terms)]
                    if by_q:
                        matching = by_q
                if intent.category:
                    cat_terms = DESSERT if intent.category == "dessert" else LIGHT
                    by_c = [d for d in matching if any(w in normalized(d["name"]) for w in cat_terms)]
                    if by_c:
                        matching = by_c
                cheapest = min(d["price"] for d in matching)
                if cheapest > budget:
                    label_target = intent.category or intent.query or "matching dish"
                    alts.append({"label": f"Raise budget to ₹{cheapest} ({label_target})", "prompt": f"{label_target} under {cheapest}"})
                under_budget = [d for d in eligible if d["price"] <= budget]
                if under_budget and (intent.query or intent.category):
                    alts.append({"label": f"Other safe dishes under ₹{budget}", "prompt": f"show choices under {budget}"})
            if not alts and eligible:
                alts.append({"label": "Browse all safe choices", "prompt": "show options"})
            if alts:
                state["safe_alternatives"] = alts[:2]
            return "I couldn't find a dish matching those constraints. Would you like to change the dish or budget? I won't relax your diet or allergen exclusions.", "clarify"
        candidates.sort(key=lambda d: (-d["rating"], d["eta_minutes"], d["price"], d["id"]))
        state["choices"] = list({d["id"]: d for d in candidates}.values())[:4]
        state["choice_quantity"] = intent.quantity
        if not swapping and browsing:
            return prefix + "Here are matching dishes. Compare the details and choose one to add to your cart. Nothing has been ordered.", "choices"
        chosen = candidates[0]
        menu = await tools.call("get_menu", restaurant_id=chosen["restaurant_id"])
        if not any(d["id"] == chosen["id"] for d in menu):
            return "That dish is no longer available. Please try another dish.", "refuse"
        await tools.call("add_to_cart", dish_id=chosen["id"], quantity=intent.quantity,
                         mode="set" if replace else "add",
                         **({"replace_dish_id": replace[0]["dish"]["id"]} if replace else {}))
        state["choice_replace_id"] = chosen["id"]
        state["excluded"] = sorted(excluded)
        state["max_total"] = budget
        state["diet"] = intent.diet
        return await self._preview(tools, state, prefix)
