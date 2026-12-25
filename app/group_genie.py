"""Deterministic Group Genie planner: one open restaurant, per-person constraints, hard budget."""
from __future__ import annotations

import re

from .commerce import ALLERGENS, ALIASES, Problem, expand_allergen, normalized, strictest_diet
from . import groups

WORDS_TO_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _to_int(raw: str) -> int:
    return int(raw) if raw.isdigit() else WORDS_TO_NUM.get(raw.lower(), 0)


def parse_group_request(text: str) -> dict | None:
    """Return a structured group spec if text clearly describes a multi-person meal request."""
    lower = text.lower()
    t = normalized(text)
    count_match = re.search(
        r"\b(?:for|dinner for|lunch for|meal for|order for|feed)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
        t,
    )
    if not count_match:
        count_match = re.search(r"\b(\d+|two|three|four|five|six|seven|eight)\s+(?:people|persons|friends|diners|guests)\b", t)
    if not count_match:
        return None
    headcount = _to_int(count_match[1])
    if headcount < 2:
        return None

    # Ignore non-group quantity commands like "make it 2 dosas" when no group cue is present.
    has_group_cue = bool(
        re.search(r"\b(?:dinner|lunch|breakfast|meal|group|people|persons|friends|diners|guests)\b", t)
        or re.search(r"\b(?:one|two|three|four|\d+)\s+(?:jain|veg|vegetarian|eggetarian|spicy|mild|peanut|dairy|gluten|soy|egg|shellfish|nut|allergy)\b", t)
    )
    if not has_group_cue:
        return None

    budget = None
    for money in re.finditer(
        r"\b(?:under|below|within|budget(?:\s+(?:of|to|is))?|max(?:imum)?|less than|up to)\s*[:=]?\s*(?:rs\.?|inr|₹)?\s*(\d+(?:,\d{3})*)\b",
        lower,
    ):
        if not re.match(r"\s*(?:minutes?|mins?|hours?|hrs?|seconds?|secs?)\b", lower[money.end():]):
            budget = int(money[1].replace(",", ""))

    seats: list[dict] = []
    num_pat = r"(one|two|three|four|five|six|seven|eight|\d+)"
    consumed_spans: list[tuple[int, int]] = []

    def add_seat(label: str, diet=None, allergens=None, min_spice=None, max_spice=None):
        seats.append({
            "label": label,
            "diet": diet,
            "allergens": sorted(set(allergens or [])),
            "min_spice": min_spice,
            "max_spice": max_spice,
        })

    # Per-person dietary preferences
    for m in re.finditer(rf"\b{num_pat}\s+(jain|vegetarian|veg|eggetarian)\b", t):
        cnt = _to_int(m[1])
        diet = {"jain": "jain", "vegetarian": "veg", "veg": "veg", "eggetarian": "eggetarian"}[m[2]]
        label = {"jain": "Jain", "veg": "Vegetarian", "eggetarian": "Eggetarian"}[diet]
        for _ in range(cnt):
            add_seat(label, diet=diet)
        consumed_spans.append(m.span())

    # Per-person allergen exclusions
    aliases = {normalized(k): expand_allergen(k) for k in ALLERGENS | set(ALIASES)}
    allergen_pat = "|".join(re.escape(k) for k in sorted(aliases, key=len, reverse=True))
    for m in re.finditer(rf"\b{num_pat}\s+({allergen_pat})\s+(?:allergy|free|intolerant|avoid)\b", t):
        cnt = _to_int(m[1])
        canons = list(aliases[m[2]])
        label = "No " + " & ".join(c.replace("_", " ") for c in canons)
        for _ in range(cnt):
            add_seat(label, allergens=canons)
        consumed_spans.append(m.span())

    # Per-person spice preferences
    for m in re.finditer(rf"\b{num_pat}\s+(?:(?:like|likes|want|wants|prefer|prefers)\s+)?(spicy|hot|teekha|mild|less spicy|not spicy)\b", t):
        cnt = _to_int(m[1])
        is_mild = m[2] in ("mild", "less spicy", "not spicy")
        for _ in range(cnt):
            add_seat(
                "Mild" if is_mild else "Spicy",
                min_spice=None if is_mild else 4,
                max_spice=2 if is_mild else None,
            )
        consumed_spans.append(m.span())

    # Global allergen exclusions that aren't tied to one person ("without nuts", "no dairy")
    global_excluded = []
    exclusions = lower.replace("_", " ").replace("-", " ")
    for m in re.finditer(rf"\b(?:no|without|avoid|allergic to)\s+({allergen_pat})\b", exclusions):
        global_excluded.extend(aliases[m[1]])

    return {
        "headcount": headcount,
        "budget": budget,
        "seats": seats,
        "global_excluded": sorted(set(global_excluded)),
    }


def _dish_fits_seat(commerce, raw_d, profile, seat, global_excluded):
    extra = sorted(set(seat.get("allergens") or []) | set(global_excluded))
    diet = strictest_diet(profile.diet, seat.get("diet"))
    if commerce.unsafe(raw_d, profile, extra, diet):
        return False
    if seat.get("min_spice") is not None and raw_d["spice_level"] < seat["min_spice"]:
        return False
    if seat.get("max_spice") is not None and raw_d["spice_level"] > seat["max_spice"]:
        return False
    return True


def _seat_reasons(dish_dict, seat, profile, global_excluded):
    reasons = []
    diet = strictest_diet(profile.diet, seat.get("diet"))
    if diet == "jain":
        reasons.append("Jain-friendly vegetarian")
    elif diet == "veg":
        reasons.append("Vegetarian")
    elif diet == "eggetarian":
        reasons.append("Eggetarian-friendly")
    else:
        reasons.append({"veg": "Vegetarian", "egg": "Contains egg", "nonveg": "Non-vegetarian"}[dish_dict["veg_type"]])
    excl = sorted(set(profile.allergens) | set(seat.get("allergens") or []) | set(global_excluded))
    if excl:
        reasons.append("No listed " + ", ".join(a.replace("_", " ") for a in excl))
    if seat.get("min_spice") is not None:
        reasons.append(f"Spicy ({dish_dict['spice_level']}/5)")
    elif seat.get("max_spice") is not None:
        reasons.append(f"Mild ({dish_dict['spice_level']}/5)")
    else:
        reasons.append(f"Spice {dish_dict['spice_level']}/5")
    return reasons


def plan_group(commerce, uid: str, spec: dict) -> dict:
    """Deterministically select one dish per person from a single open restaurant within budget."""
    headcount = spec["headcount"]
    budget = spec.get("budget")
    if headcount > 8:
        return {
            "possible": False,
            "headcount": headcount,
            "budget": budget,
            "reason": "Group orders support up to 8 people. Split into smaller groups or lower the count.",
            "assignments": [],
        }
    seats = list(spec.get("seats") or [])
    if len(seats) > headcount:
        return {
            "possible": False,
            "headcount": headcount,
            "budget": budget,
            "reason": f"You listed {len(seats)} individual preferences for {headcount} people. Clarify who gets which rule.",
            "assignments": [],
        }
    while len(seats) < headcount:
        seats.append({"label": "Flexible", "diet": None, "allergens": [], "min_spice": None, "max_spice": None})

    profile = commerce.profile(uid)
    global_excluded = list(spec.get("global_excluded") or [])
    state = commerce.chat_state(uid)
    effective_budget = budget if budget is not None else state.get("max_total")
    # Order most-constrained seats first so scarce Jain / allergen picks reserve valid options.
    indexed_seats = list(enumerate(seats))
    indexed_seats.sort(key=lambda item: (
        -(2 if item[1].get("diet") == "jain" else 1 if item[1].get("diet") else 0),
        -len(item[1].get("allergens") or []),
        -(1 if item[1].get("min_spice") or item[1].get("max_spice") else 0),
        item[0],
    ))

    best = None
    best_score = None

    for r in commerce.restaurants.values():
        if r["city"] != profile.city or not r["is_open"]:
            continue
        menu = commerce.by_restaurant[r["id"]]
        # Build sorted candidate lists per seat (cheapest first for budget feasibility, then highest-rated).
        seat_options: dict[int, list[dict]] = {}
        feasible = True
        for orig_idx, seat in indexed_seats:
            cands = []
            for raw_d in menu:
                if _dish_fits_seat(commerce, raw_d, profile, seat, global_excluded):
                    cands.append(commerce.dish(raw_d, profile).model_dump())
            if not cands:
                feasible = False
                break
            cands.sort(key=lambda d: (d["price"], -d["rating"], d["id"]))
            seat_options[orig_idx] = cands
        if not feasible:
            continue

        # Lower-bound budget check: sum of cheapest valid dish per seat.
        min_sum = sum(seat_options[idx][0]["price"] for idx, _ in indexed_seats)
        if effective_budget is not None and min_sum > effective_budget:
            continue

        # Choose cheapest feasible baseline, then greedily upgrade each seat for diversity & rating within budget.
        picked: dict[int, dict] = {}
        used_ids: set[str] = set()
        total = 0
        for orig_idx, _ in indexed_seats:
            cands = seat_options[orig_idx]
            # Prefer cheapest unused dish if budget permits.
            remaining_min = sum(
                seat_options[i][0]["price"]
                for i, _ in indexed_seats
                if i != orig_idx and i not in picked
            )
            chosen = cands[0]
            for cand in cands:
                if cand["id"] not in used_ids:
                    if effective_budget is None or total + cand["price"] + remaining_min <= effective_budget:
                        chosen = cand
                        break
            picked[orig_idx] = chosen
            used_ids.add(chosen["id"])
            total += chosen["price"]

        # Upgrade pass: try higher-rated distinct options that keep total <= effective_budget.
        if effective_budget is not None:
            for orig_idx, _ in indexed_seats:
                current = picked[orig_idx]
                base = total - current["price"]
                upgrades = sorted(
                    seat_options[orig_idx],
                    key=lambda d: (0 if d["id"] not in used_ids else 1, -d["rating"], d["eta_minutes"], d["price"], d["id"]),
                )
                for cand in upgrades:
                    if base + cand["price"] <= effective_budget:
                        if cand["rating"] > current["rating"] or (cand["id"] not in used_ids and current["id"] in {picked[k]["id"] for k in picked if k != orig_idx}):
                            used_ids.discard(current["id"])
                            picked[orig_idx] = cand
                            used_ids.add(cand["id"])
                            total = base + cand["price"]
                            break

        distinct = len({picked[i]["id"] for i in picked})
        avg_rating = sum(picked[i]["rating"] for i in picked) / headcount
        score = (distinct, round(avg_rating, 3), r["rating"], -total)
        if best_score is None or score > best_score:
            best_score = score
            assignments = []
            for idx in range(headcount):
                seat = seats[idx]
                d = picked[idx]
                assignments.append({
                    "seat": idx + 1,
                    "label": seat["label"],
                    "dish_id": d["id"],
                    "name": d["name"],
                    "price": d["price"],
                    "eta_minutes": d["eta_minutes"],
                    "rating": d["rating"],
                    "veg_type": d["veg_type"],
                    "jain_friendly": d["jain_friendly"],
                    "spice_level": d["spice_level"],
                    "allergens": d["allergens"],
                    "reasons": _seat_reasons(d, seat, profile, global_excluded),
                })
            best = {
                "possible": True,
                "headcount": headcount,
                "budget": effective_budget,
                "restaurant_id": r["id"],
                "restaurant_name": r["name"],
                "cuisine": r["cuisine"],
                "city": r["city"],
                "rating": r["rating"],
                "total": total,
                "remaining_budget": (effective_budget - total) if effective_budget is not None else None,
                "eta_minutes": max(a["eta_minutes"] for a in assignments),
                "host_diet_applied": profile.diet,
                "host_allergens_applied": list(profile.allergens),
                "assignments": assignments,
            }

    if not best:
        return {
            "possible": False,
            "headcount": headcount,
            "budget": effective_budget,
            "reason": (
                f"No single open restaurant in {profile.city} could satisfy all {headcount} people's "
                f"diet, allergen, and spice rules"
                + (f" within ₹{effective_budget:,}." if effective_budget is not None else ".")
                + " Nothing was added or relaxed."
            ),
            "assignments": [],
        }
    return best


def create_draft_from_plan(commerce, uid: str, plan: dict) -> dict:
    """Revalidate a stored plan and persist it as an owned group draft via app.groups."""
    if not plan or not plan.get("possible") or not plan.get("assignments"):
        raise Problem("No valid group plan is available to add.")
    profile = commerce.profile(uid)
    budget = plan.get("budget") or max(plan["total"], profile.budget)
    if plan["total"] > budget:
        raise Problem("Group plan exceeds the agreed budget.", "constraint_violation", 422)
    # Revalidate every dish fresh against current catalogue, open status, and host profile.
    quantities: dict[str, int] = {}
    for item in plan["assignments"]:
        raw = commerce.dishes.get(item["dish_id"])
        if not raw:
            raise Problem(f"{item['name']} is no longer available.", "not_found", 404)
        if reason := commerce.unsafe(raw, profile):
            raise Problem(reason, "constraint_violation", 422)
        quantities[raw["id"]] = quantities.get(raw["id"], 0) + 1
    draft = groups.create(
        commerce,
        uid,
        f"Group Genie · {plan['restaurant_name']}"[:80],
        int(budget),
    )
    for dish_id, qty in quantities.items():
        draft = groups.change_item(commerce, uid, draft["id"], dish_id, qty)
    return draft
