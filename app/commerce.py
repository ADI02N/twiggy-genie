from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
CENTERS = {"Bengaluru": (12.9716, 77.5946), "Mumbai": (19.076, 72.8777),
           "Delhi": (28.6139, 77.209), "Hyderabad": (17.385, 78.4867),
           "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567)}
ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}
ALIASES = {"peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
           "ground nut": "peanut", "ground nuts": "peanut",
           "moongfali": "peanut", "moongphali": "peanut", "mungfali": "peanut", "mungphali": "peanut",
           "singdana": "peanut", "shengdana": "peanut",
           "nut": "tree_nut", "nuts": "tree_nut", "tree nuts": "tree_nut", "tree nut": "tree_nut",
           "cashew": "tree_nut", "cashews": "tree_nut", "almond": "tree_nut", "almonds": "tree_nut",
           "walnut": "tree_nut", "walnuts": "tree_nut", "pistachio": "tree_nut", "pistachios": "tree_nut",
           "kaju": "tree_nut", "badam": "tree_nut", "akhrot": "tree_nut", "pista": "tree_nut",
           "milk": "dairy", "eggs": "egg", "wheat": "gluten",
           "prawns": "shellfish", "prawn": "shellfish", "shrimp": "shellfish", "shrimps": "shellfish",
           "crab": "shellfish", "crabs": "shellfish", "shell fish": "shellfish", "shellfishes": "shellfish"}
# Unqualified "nut"/"nuts" excludes both peanuts and tree nuts for food safety;
# explicit "tree nut"/"tree nuts" maps strictly to tree_nut.
EXPANDED_ALIASES = {"nut": ("peanut", "tree_nut"), "nuts": ("peanut", "tree_nut")}


def expand_allergen(raw: str) -> tuple[str, ...]:
    key = raw.lower().strip().replace("_", " ").replace("-", " ")
    key = " ".join(key.split())
    if key in EXPANDED_ALIASES:
        return EXPANDED_ALIASES[key]
    return (ALIASES.get(key, ALIASES.get(key.replace(" ", "_"), key.replace(" ", "_"))),)
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
POLICY_FIELDS = ("max_total", "max_eta", "min_spice", "max_spice", "diet", "excluded")


def strictest_diet(*diets):
    rank={"nonveg":0,"eggetarian":1,"veg":2,"jain":3}
    return max((d for d in diets if d),key=rank.get)


class Problem(Exception):
    def __init__(self, message: str, code: str = "invalid_request", status: int = 400):
        super().__init__(message)
        self.code, self.status = code, status


class CartChange(BaseModel):
    dish_id: str = Field(min_length=1, max_length=100)
    quantity: int = Field(default=1, ge=0, le=99, strict=True)
    mode: Literal["add", "set", "remove"] = "add"
    replace_dish_id: str | None = None


def cart_conflict(cart, state):
    if state.get("max_total") is not None and cart["total"] > state["max_total"]:
        return f"That cart would exceed your ₹{state['max_total']} limit. Change the quantity or budget.", "clarify"
    if state.get("max_eta") is not None and cart["eta_minutes"] > state["max_eta"]:
        return f"That cart does not meet your {state['max_eta']}-minute arrival limit. Choose a replacement or change the limit.", "clarify"
    for item in cart["items"]:
        d, diet = item["dish"], state.get("diet")
        if set(d["allergens"]) & set(state.get("excluded", [])):
            return "A cart item conflicts with your allergen restriction. Remove it or choose a safe alternative.", "refuse"
        if ((diet == "jain" and not d["jain_friendly"]) or (diet in ("veg", "jain") and d["veg_type"] != "veg") or
                (diet == "eggetarian" and d["veg_type"] == "nonveg")):
            return "A cart item conflicts with your diet. Remove it or choose a safe alternative.", "refuse"
        if ((state.get("min_spice") is not None and d["spice_level"] < state["min_spice"]) or
                (state.get("max_spice") is not None and d["spice_level"] > state["max_spice"])):
            return "A cart item conflicts with your spice preference. Choose a replacement.", "clarify"
    return None


class Profile(BaseModel):
    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(default=500, gt=0, le=100000)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("city")
    @classmethod
    def city_name(cls, value):
        name = next((c for c in CENTERS if c.lower() == value.strip().lower()), None)
        if name is None:
            raise ValueError("Choose one of the six supported cities")
        return name

    @field_validator("allergens")
    @classmethod
    def allergen_names(cls, values):
        result = sorted({item for v in values for item in expand_allergen(v)})
        if any(v not in ALLERGENS for v in result):
            raise ValueError("Unsupported allergen")
        return result


class SearchFilters(BaseModel):
    query: str = Field(default="",max_length=200)
    cuisine: str | None = Field(default=None,max_length=100)
    diet: Diet | None = None
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    city: str | None = None
    restaurant_name: str | None = Field(default=None,max_length=100)
    veg: bool | None = None
    max_price: int | None = Field(default=None,ge=0,le=100000)
    max_eta_minutes: int | None = Field(default=None,gt=0,le=1440)
    min_rating: float | None = Field(default=None,ge=0,le=5)
    min_spice: int | None = Field(default=None,ge=1,le=5)
    max_spice: int | None = Field(default=None,ge=1,le=5)
    allergens: list[str] | None = None
    limit: int = Field(default=10,ge=1,le=20)

    @field_validator("allergens")
    @classmethod
    def valid_allergens(cls,value):
        return Profile.allergen_names(value) if value is not None else None


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    restaurant_name: str
    cuisine: str


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    price_band: int
    min_price: int
    eta_minutes: int
    matching_dishes: list[Dish]


class CartItem(BaseModel):
    dish: Dish
    quantity: int
    subtotal: int


class Cart(BaseModel):
    items: list[CartItem]
    total: int
    eta_minutes: int
    currency: str = "INR"


class Preview(BaseModel):
    cart: Cart
    confirmation_id: str
    expires_in_seconds: int
    requires_extra_confirmation: bool
    over_default_budget: bool
    address: str


class Order(BaseModel):
    order_id: str
    status: str
    cart: Cart
    address: str
    created_at: float


class Placement(BaseModel):
    status: Literal["placed", "extra_confirmation_required"]
    order: Order | None = None
    confirmation_id: str | None = None
    message: str


def normalized(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def dish_allergens(d):
    # Labels are authoritative, with conservative explicit ingredient-name checks.
    names = normalized(d["name"])
    allergens = set(d["allergens"])
    for allergen, words in {
        "peanut": ("peanut",), "shellfish": ("prawn", "shrimp", "crab"),
        "egg": ("egg",), "dairy": ("paneer", "butter", "rasmalai", "custard"),
    }.items():
        if any(re.search(r"\b" + w + r"\b", names) for w in words):
            allergens.add(allergen)
    return sorted(allergens)


def distance_km(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    x = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lng2-lng1)/2)**2
    return 6371 * 2 * math.asin(min(1, math.sqrt(x)))


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


class Commerce:
    TTL = 300
    STATES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")

    def __init__(self, path=None):
        self.path = str(path or os.getenv("TWIGGY_DB", ROOT / "data" / "twiggy.sqlite3"))
        self.restaurants = {r["id"]: r for r in json.loads((ROOT / "data/restaurants.json").read_text(encoding="utf8"))}
        self.dishes = {d["id"]: d for d in json.loads((ROOT / "data/dishes.json").read_text(encoding="utf8"))}
        self.by_restaurant = {rid: [] for rid in self.restaurants}
        for d in self.dishes.values():
            self.by_restaurant[d["restaurant_id"]].append(d)
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE,
                salt TEXT, password_hash TEXT, profile TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id),
                expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS cart(uid TEXT NOT NULL REFERENCES users(id), dish_id TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 99), PRIMARY KEY(uid,dish_id));
            CREATE TABLE IF NOT EXISTS revisions(uid TEXT PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS previews(id TEXT PRIMARY KEY, uid TEXT NOT NULL, revision INTEGER NOT NULL,
                expires REAL NOT NULL, stage INTEGER NOT NULL, used INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, uid TEXT NOT NULL, cart TEXT NOT NULL,
                address TEXT NOT NULL, created REAL NOT NULL, cancelled INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS chat(uid TEXT PRIMARY KEY, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL,
                role TEXT NOT NULL, content TEXT NOT NULL, created REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS messages_user ON messages(uid,id);
            """)
        from .groups import initialize
        initialize(self)
        from .insights import initialize as initialize_insights
        initialize_insights(self)
        from .browse import initialize as initialize_browse
        initialize_browse(self)

    @contextmanager
    def db(self, write=False):
        from . import turso
        if turso.is_configured():
            db = turso.connect()
        else:
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _issue(self, db, uid):
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO tokens VALUES (?,?,?)", (
            hashlib.sha256(token.encode()).hexdigest(), uid, time.time()+86400*7))
        return token

    def create_user(self, profile: Profile, email=None, password=None):
        uid = secrets.token_hex(16)
        salt = secrets.token_hex(16) if password else None
        digest = password_hash(password, salt) if password else None
        with self.db(True) as db:
            try:
                db.execute("INSERT INTO users VALUES (?,?,?,?,?)",
                           (uid, email, salt, digest, profile.model_dump_json()))
            except sqlite3.IntegrityError:
                raise Problem("Account already exists", "duplicate_account", 409)
            db.execute("INSERT INTO revisions VALUES (?,0)", (uid,))
            return self._issue(db, uid)

    def login(self, email, password):
        with self.db(True) as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email.lower().strip(),)).fetchone()
            if not user or not user["salt"] or not hmac.compare_digest(
                    password_hash(password, user["salt"]), user["password_hash"]):
                raise Problem("Invalid credentials", "unauthorized", 401)
            return self._issue(db, user["id"])

    def auth(self, token):
        with self.db() as db:
            row = db.execute("SELECT uid FROM tokens WHERE hash=? AND expires>?",
                             (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
        if not row:
            raise Problem("Valid bearer token required", "unauthorized", 401)
        return row["uid"]

    def _profile(self, db, uid):
        row = db.execute("SELECT profile FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            raise Problem("Unknown user", "unauthorized", 401)
        return Profile.model_validate_json(row["profile"])

    def profile(self, uid):
        with self.db() as db:
            return self._profile(db, uid)

    def update_profile(self, uid, profile):
        with self.db(True) as db:
            db.execute("UPDATE users SET profile=? WHERE id=?", (profile.model_dump_json(), uid))
            for row in db.execute("SELECT dish_id FROM cart WHERE uid=?", (uid,)).fetchall():
                if self.unsafe(self.dishes[row["dish_id"]], profile):
                    db.execute("DELETE FROM cart WHERE uid=? AND dish_id=?", (uid, row["dish_id"]))
            self._bump(db, uid)
            from .groups import invalidate_member
            invalidate_member(self,db,uid)
        return profile

    def unsafe(self, d, p, extra_allergens=(), diet=None):
        r = self.restaurants[d["restaurant_id"]]
        if not r["is_open"]:
            return "Restaurant is closed"
        if r["city"] != p.city:
            return "Restaurant is outside your delivery city"
        for rule in (p.diet, diet):
            if rule == "jain" and (d["veg_type"] != "veg" or not d["jain_friendly"]):
                return "Dish is not Jain-friendly"
            if rule == "veg" and d["veg_type"] != "veg":
                return "Dish violates vegetarian diet"
            if rule == "eggetarian" and d["veg_type"] not in ("veg", "egg"):
                return "Dish violates eggetarian diet"
        overlap = set(dish_allergens(d)) & (set(p.allergens) | set(extra_allergens))
        if overlap:
            return "Dish contains excluded allergen(s): " + ", ".join(sorted(overlap))
        return None

    def dish(self, d, p):
        r = self.restaurants[d["restaurant_id"]]
        origin = (p.lat, p.lng) if p.lat is not None and p.lng is not None else CENTERS[p.city]
        travel = math.ceil(distance_km(origin, (r["lat"], r["lng"])) * 60 / 25)
        return Dish(**{**d, "allergens": dish_allergens(d)}, eta_minutes=d["prep_minutes"]+travel,
                    restaurant_name=r["name"], cuisine=r["cuisine"])

    def search(self, uid, query="", cuisine=None, diet=None, veg=None, max_price=None,
               min_rating=None, max_eta_minutes=None, min_spice=None, max_spice=None,
               allergens=None, city=None, restaurant_name=None, limit=10, veg_type=None):
        p = self.profile(uid)
        if city and normalized(city) != normalized(p.city):
            raise Problem("Search city must match your delivery profile")
        if veg is True:
            diet = "veg"
        excluded = [ALIASES.get(a.lower(), a.lower()) for a in (allergens or [])]
        q = normalized(query)
        out = []
        for r in self.restaurants.values():
            if r["city"] != p.city or not r["is_open"]:
                continue
            if cuisine and normalized(cuisine) not in normalized(r["cuisine"]):
                continue
            if restaurant_name and normalized(restaurant_name) not in normalized(r["name"]):
                continue
            if min_rating is not None and r["rating"] < min_rating:
                continue
            matches = []
            for raw in self.by_restaurant[r["id"]]:
                if self.unsafe(raw, p, excluded, diet):
                    continue
                if veg_type and raw["veg_type"] != veg_type:
                    continue
                d = self.dish(raw, p)
                if q and not all(w in normalized(d.name+" "+r["name"]+" "+r["cuisine"]) for w in q.split()):
                    continue
                if max_price is not None and d.price > max_price:
                    continue
                if max_eta_minutes is not None and d.eta_minutes > max_eta_minutes:
                    continue
                if min_spice is not None and d.spice_level < min_spice:
                    continue
                if max_spice is not None and d.spice_level > max_spice:
                    continue
                matches.append(d)
            if matches:
                matches.sort(key=lambda d: (-d.rating, d.eta_minutes, d.price, d.id))
                out.append(Restaurant(id=r["id"], name=r["name"], city=r["city"], cuisine=r["cuisine"],
                    rating=r["rating"], is_open=True, price_band=r["price_band"],
                    min_price=min(d.price for d in matches), eta_minutes=min(d.eta_minutes for d in matches),
                    matching_dishes=matches[:10]))
        out.sort(key=lambda r: (-r.matching_dishes[0].rating, r.matching_dishes[0].eta_minutes, r.name))
        return out[:max(1, min(limit, 20))]

    def menu(self, uid, restaurant_id, **filters):
        p = self.profile(uid)
        r = self.restaurants.get(restaurant_id)
        if not r or r["city"] != p.city:
            raise Problem("Restaurant not found in delivery city", "not_found", 404)
        parsed=SearchFilters.model_validate(filters)
        results=[]
        for raw in self.by_restaurant[restaurant_id]:
            if self.unsafe(raw,p,parsed.allergens or [],"veg" if parsed.veg else parsed.diet):
                continue
            if parsed.veg_type and raw["veg_type"] != parsed.veg_type:
                continue
            d=self.dish(raw,p)
            if any(value is not None and actual>value for actual,value in ((d.price,parsed.max_price),(d.eta_minutes,parsed.max_eta_minutes),(d.spice_level,parsed.max_spice))):
                continue
            if any(value is not None and actual<value for actual,value in ((d.rating,parsed.min_rating),(d.spice_level,parsed.min_spice))):
                continue
            if parsed.query and not all(w in normalized(d.name) for w in normalized(parsed.query).split()):
                continue
            results.append(d)
        return results

    def _bump(self, db, uid):
        db.execute("UPDATE revisions SET version=version+1 WHERE uid=?", (uid,))
        db.execute("UPDATE previews SET used=1 WHERE uid=? AND used=0", (uid,))

    def _cart(self, db, uid):
        p = self._profile(db, uid)
        items = [CartItem(dish=self.dish(self.dishes[r["dish_id"]], p), quantity=r["quantity"],
                          subtotal=self.dishes[r["dish_id"]]["price"]*r["quantity"])
                 for r in db.execute("SELECT * FROM cart WHERE uid=? ORDER BY dish_id", (uid,))]
        return Cart(items=items, total=sum(i.subtotal for i in items),
                    eta_minutes=max((i.dish.eta_minutes for i in items), default=0))

    def cart(self, uid):
        with self.db() as db:
            return self._cart(db, uid)

    def change_cart(self, uid, dish_id, quantity=1, mode="add", replace_dish_id=None):
        return self.batch_cart(uid, [CartChange(dish_id=dish_id, quantity=quantity, mode=mode, replace_dish_id=replace_dish_id)])

    def batch_cart(self, uid, changes, replace_cart=False):
        if not 1 <= len(changes) <= 20:
            raise Problem("Choose between 1 and 20 cart changes")
        changes = [CartChange.model_validate(c) for c in changes]
        with self.db(True) as db:
            p = self._profile(db, uid)
            if replace_cart:
                db.execute("DELETE FROM cart WHERE uid=?", (uid,))
            reducing = not replace_cart
            for c in changes:
                d = self.dishes.get(c.dish_id)
                if not d:
                    raise Problem("Unknown dish", "not_found", 404)
                if c.replace_dish_id is not None:
                    reducing = False
                    if c.mode != "set" or not c.quantity:
                        raise Problem("Replacement requires a positive absolute quantity")
                    if not db.execute("SELECT 1 FROM cart WHERE uid=? AND dish_id=?", (uid,c.replace_dish_id)).fetchone():
                        raise Problem("The suggested cart item has changed. Search again.", "stale_choice", 409)
                    db.execute("DELETE FROM cart WHERE uid=? AND dish_id=?", (uid,c.replace_dish_id))
                old = db.execute("SELECT quantity FROM cart WHERE uid=? AND dish_id=?", (uid,c.dish_id)).fetchone()
                old_qty = old[0] if old else 0
                new_qty = old_qty+c.quantity if c.mode=="add" else c.quantity if c.mode=="set" else 0
                if new_qty > 99:
                    raise Problem("Maximum quantity per item is 99")
                reducing = reducing and new_qty <= old_qty
                if new_qty:
                    if reason := self.unsafe(d,p):
                        raise Problem(reason,"constraint_violation",422)
                    db.execute("INSERT INTO cart VALUES (?,?,?) ON CONFLICT(uid,dish_id) DO UPDATE SET quantity=excluded.quantity",(uid,c.dish_id,new_qty))
                else:
                    db.execute("DELETE FROM cart WHERE uid=? AND dish_id=?",(uid,c.dish_id))
            if not reducing:
                self._validate_cart(db,uid)
            self._bump(db, uid)
            return self._cart(db, uid)

    def _validate_cart(self, db, uid):
        p, cart = self._profile(db, uid), self._cart(db, uid)
        if not cart.items:
            raise Problem("Cart is empty", "empty_cart")
        for item in cart.items:
            if reason := self.unsafe(self.dishes[item.dish.id], p):
                raise Problem(reason, "constraint_violation", 422)
        row = db.execute("SELECT state FROM chat WHERE uid=?",(uid,)).fetchone()
        if conflict := cart_conflict(cart.model_dump(),json.loads(row[0]) if row else {}):
            raise Problem(conflict[0], "constraint_violation",422)
        from .groups import validate_checkout
        validate_checkout(self,db,uid,cart)
        return p, cart

    def _make_preview(self, db, uid, stage):
        version = db.execute("SELECT version FROM revisions WHERE uid=?", (uid,)).fetchone()[0]
        key = secrets.token_urlsafe(24)
        db.execute("INSERT INTO previews VALUES (?,?,?,?,?,0)", (key, uid, version, time.time()+self.TTL, stage))
        return key

    def preview(self, uid):
        with self.db(True) as db:
            p, cart = self._validate_cart(db, uid)
            db.execute("UPDATE previews SET used=1 WHERE uid=? AND used=0", (uid,))
            return Preview(cart=cart, confirmation_id=self._make_preview(db, uid, 1),
                expires_in_seconds=self.TTL, requires_extra_confirmation=cart.total>2000,
                over_default_budget=cart.total>p.budget, address=p.address or p.city+" city centre (demo)")

    def place(self, uid, confirmation_id):
        with self.db(True) as db:
            row = db.execute("SELECT * FROM previews WHERE id=? AND uid=?", (confirmation_id, uid)).fetchone()
            version = db.execute("SELECT version FROM revisions WHERE uid=?", (uid,)).fetchone()[0]
            if not row or row["used"] or row["expires"]<=time.time() or row["revision"]!=version:
                raise Problem("A fresh, valid confirmation from preview_order is required", "invalid_confirmation", 409)
            p, cart = self._validate_cart(db, uid)
            db.execute("UPDATE previews SET used=1 WHERE id=?", (confirmation_id,))
            if cart.total>2000 and row["stage"]==1:
                return Placement(status="extra_confirmation_required", confirmation_id=self._make_preview(db, uid, 2),
                                 message="Total exceeds ₹2,000. Ask the user to explicitly confirm again.")
            oid, created = "TG-"+secrets.token_hex(6).upper(), time.time()
            address = p.address or p.city+" city centre (demo)"
            db.execute("INSERT INTO orders VALUES (?,?,?,?,?,0)", (oid, uid, cart.model_dump_json(), address, created))
            db.execute("DELETE FROM cart WHERE uid=?", (uid,))
            from .groups import finish_checkout
            finish_checkout(db,uid,oid)
            self._bump(db, uid)
            return Placement(status="placed", order=Order(order_id=oid, status="PLACED", cart=cart,
                address=address, created_at=created), message="Order placed.")

    def _order(self, row):
        if not row:
            raise Problem("Order not found", "not_found", 404)
        step = max(1, int(os.getenv("TWIGGY_STATUS_SECONDS", "15")))
        status = "CANCELLED" if row["cancelled"] else self.STATES[min(4, max(0, int((time.time()-row["created"])/step)))]
        return Order(order_id=row["id"], status=status, cart=Cart.model_validate_json(row["cart"]),
                     address=row["address"], created_at=row["created"])

    def track(self, uid, order_id):
        with self.db() as db:
            return self._order(db.execute("SELECT * FROM orders WHERE id=? AND uid=?", (order_id, uid)).fetchone())

    def cancel(self, uid, order_id):
        with self.db(True) as db:
            order = self._order(db.execute("SELECT * FROM orders WHERE id=? AND uid=?", (order_id, uid)).fetchone())
            if order.status not in ("PLACED", "ACCEPTED", "CANCELLED"):
                raise Problem("Order can only be cancelled before preparation", "cannot_cancel", 409)
            db.execute("UPDATE orders SET cancelled=1 WHERE id=? AND uid=?", (order_id, uid))
            return order.model_copy(update={"status": "CANCELLED"})

    def chat_state(self, uid, state=None):
        with self.db(state is not None) as db:
            if state is not None:
                old = db.execute("SELECT state FROM chat WHERE uid=?",(uid,)).fetchone()
                before = json.loads(old[0]) if old else {}
                if any(before.get(k)!=state.get(k) for k in POLICY_FIELDS):
                    self._bump(db,uid)
                    from .groups import invalidate_member
                    invalidate_member(self,db,uid)
                db.execute("INSERT INTO chat VALUES (?,?) ON CONFLICT(uid) DO UPDATE SET state=excluded.state",
                           (uid, json.dumps(state)))
                return state
            row = db.execute("SELECT state FROM chat WHERE uid=?", (uid,)).fetchone()
            return json.loads(row[0]) if row else {}

    def logout(self, token):
        with self.db(True) as db:
            db.execute("DELETE FROM tokens WHERE hash=?",(hashlib.sha256(token.encode()).hexdigest(),))

    def history(self, uid, limit=20):
        with self.db() as db:
            return [self._order(r) for r in db.execute("SELECT * FROM orders WHERE uid=? ORDER BY created DESC LIMIT ?",(uid,max(1,min(limit,50))))]

    def messages(self, uid, entries=None):
        with self.db(entries is not None) as db:
            if entries is not None:
                for role,content in entries:
                    db.execute("INSERT INTO messages(uid,role,content,created) VALUES (?,?,?,?)",(uid,role,content[:6000],time.time()))
                db.execute("DELETE FROM messages WHERE uid=? AND id NOT IN (SELECT id FROM messages WHERE uid=? ORDER BY id DESC LIMIT 100)",(uid,uid))
            return [dict(r) for r in reversed(db.execute("SELECT role,content,created FROM messages WHERE uid=? ORDER BY id DESC LIMIT 60",(uid,)).fetchall())]

    def reset_chat(self, uid):
        with self.db(True) as db:
            state = db.execute("SELECT state FROM chat WHERE uid=?",(uid,)).fetchone()
            last = json.loads(state[0]).get("order_id") if state else None
            db.execute("INSERT OR REPLACE INTO chat VALUES (?,?)",(uid,json.dumps({"order_id":last} if last else {})))
            db.execute("DELETE FROM messages WHERE uid=?",(uid,))
            self._bump(db,uid)
            from .groups import invalidate_member
            invalidate_member(self,db,uid)
