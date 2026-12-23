"""Authenticated group drafts; preparing a draft never places an order."""
import json
import secrets
import time
from collections import defaultdict

from .commerce import Problem, cart_conflict


def initialize(commerce):
    with commerce.db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS food_groups(id TEXT PRIMARY KEY, owner TEXT NOT NULL, invite TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL, budget INTEGER NOT NULL, city TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0,
            closed INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS group_members(gid TEXT NOT NULL, uid TEXT NOT NULL, PRIMARY KEY(gid,uid));
        CREATE TABLE IF NOT EXISTS group_items(gid TEXT NOT NULL, uid TEXT NOT NULL, dish_id TEXT NOT NULL,
            quantity INTEGER NOT NULL, PRIMARY KEY(gid,uid,dish_id));
        CREATE TABLE IF NOT EXISTS group_checkouts(uid TEXT PRIMARY KEY, gid TEXT NOT NULL, version INTEGER NOT NULL);
        """)
        if "order_id" not in {r[1] for r in db.execute("PRAGMA table_info(food_groups)")}:
            db.execute("ALTER TABLE food_groups ADD COLUMN order_id TEXT")


def _group(db,gid,uid,owner=False):
    g=db.execute("SELECT * FROM food_groups WHERE id=?",(gid,)).fetchone()
    if not g or not db.execute("SELECT 1 FROM group_members WHERE gid=? AND uid=?",(gid,uid)).fetchone():
        raise Problem("Group not found","not_found",404)
    if owner and g["owner"]!=uid:
        raise Problem("Only the host can prepare or close this group","forbidden",403)
    return g


def _change(commerce,db,g):
    db.execute("UPDATE food_groups SET version=version+1 WHERE id=?",(g["id"],))
    commerce._bump(db,g["owner"])


def invalidate_member(commerce,db,uid):
    for g in db.execute("SELECT g.* FROM food_groups g JOIN group_members m ON g.id=m.gid WHERE m.uid=? AND g.closed=0",(uid,)).fetchall():
        _change(commerce,db,g)


def create(commerce,uid,name,budget):
    gid=secrets.token_hex(12)
    with commerce.db(True) as db:
        p=commerce._profile(db,uid)
        db.execute("INSERT INTO food_groups(id,owner,invite,name,budget,city,version,closed,created) VALUES (?,?,?,?,?,?,0,0,?)",(gid,uid,secrets.token_urlsafe(18),name,budget,p.city,time.time()))
        db.execute("INSERT INTO group_members VALUES (?,?)",(gid,uid))
    return view(commerce,uid,gid)


def join(commerce,uid,invite):
    with commerce.db(True) as db:
        g=db.execute("SELECT * FROM food_groups WHERE invite=? AND closed=0",(invite,)).fetchone()
        if not g or time.time()-g["created"]>86400:
            raise Problem("Invitation is invalid or expired","not_found",404)
        if commerce._profile(db,uid).city!=g["city"]:
            raise Problem("Group members must use the host's delivery city")
        exists=db.execute("SELECT 1 FROM group_members WHERE gid=? AND uid=?",(g["id"],uid)).fetchone()
        if not exists:
            if db.execute("SELECT COUNT(*) FROM group_members WHERE gid=?",(g["id"],)).fetchone()[0]>=8:
                raise Problem("A group supports up to eight members")
            db.execute("INSERT INTO group_members VALUES (?,?)",(g["id"],uid))
            _change(commerce,db,g)
        gid=g["id"]
    return view(commerce,uid,gid)


def _validate(commerce,db,g):
    host=commerce._profile(db,g["owner"])
    if host.city!=g["city"]:
        raise Problem("The host changed city. Start a new group.")
    rows=db.execute("SELECT * FROM group_items WHERE gid=?",(g["id"],)).fetchall()
    total=0
    quantities=defaultdict(int)
    personal=defaultdict(list)
    for r in rows:
        d=commerce.dishes.get(r["dish_id"])
        member=commerce._profile(db,r["uid"])
        if not d or member.city!=g["city"]:
            raise Problem("A group item or delivery city is no longer valid")
        for profile in (host,member):
            if reason:=commerce.unsafe(d,profile):
                raise Problem(reason,"constraint_violation",422)
        dish=commerce.dish(d,host).model_dump()
        subtotal=d["price"]*r["quantity"]
        total+=subtotal
        quantities[d["id"]]+=r["quantity"]
        personal[r["uid"]].append({"dish":dish,"quantity":r["quantity"],"subtotal":subtotal})
    if total>g["budget"]:
        raise Problem("Group total exceeds the agreed budget","constraint_violation",422)
    if len(quantities)>20 or any(q>99 for q in quantities.values()):
        raise Problem("Group exceeds the supported cart size")
    for member,items in personal.items():
        state=db.execute("SELECT state FROM chat WHERE uid=?",(member,)).fetchone()
        cart={"items":items,"total":sum(i["subtotal"] for i in items),"eta_minutes":max(i["dish"]["eta_minutes"] for i in items)}
        if conflict:=cart_conflict(cart,json.loads(state[0]) if state else {}):
            raise Problem("A member's request restriction conflicts with the draft: "+conflict[0],"constraint_violation",422)
    return quantities


def change_item(commerce,uid,gid,dish_id,quantity):
    with commerce.db(True) as db:
        g=_group(db,gid,uid)
        if g["closed"]:
            raise Problem("This group is closed")
        if quantity:
            if not db.execute("SELECT 1 FROM group_items WHERE gid=? AND uid=? AND dish_id=?",(gid,uid,dish_id)).fetchone():
                if db.execute("SELECT COUNT(*) FROM group_items WHERE gid=? AND uid=?",(gid,uid)).fetchone()[0]>=10:
                    raise Problem("Each member can add at most ten dishes")
            db.execute("INSERT INTO group_items VALUES (?,?,?,?) ON CONFLICT(gid,uid,dish_id) DO UPDATE SET quantity=excluded.quantity",(gid,uid,dish_id,quantity))
            _validate(commerce,db,g)
        else:
            db.execute("DELETE FROM group_items WHERE gid=? AND uid=? AND dish_id=?",(gid,uid,dish_id))
        _change(commerce,db,g)
    return view(commerce,uid,gid)


def view(commerce,uid,gid):
    with commerce.db() as db:
        g=_group(db,gid,uid)
        host=commerce._profile(db,g["owner"])
        members=[r[0] for r in db.execute("SELECT uid FROM group_members WHERE gid=? ORDER BY uid",(gid,))]
        items=[]
        for r in db.execute("SELECT * FROM group_items WHERE gid=? ORDER BY uid,dish_id",(gid,)):
            items.append({"dish":commerce.dish(commerce.dishes[r["dish_id"]],host).model_dump(),"quantity":r["quantity"],
                "subtotal":commerce.dishes[r["dish_id"]]["price"]*r["quantity"],"mine":r["uid"]==uid,
                "member":"Member "+str(members.index(r["uid"])+1)})
        order=commerce._order(db.execute("SELECT * FROM orders WHERE id=?",(g["order_id"],)).fetchone()) if g["order_id"] else None
        return {"id":g["id"],"name":g["name"],"city":g["city"],"budget":g["budget"],"version":g["version"],
            "closed":bool(g["closed"]),"is_host":g["owner"]==uid,"invite_code":g["invite"] if g["owner"]==uid else None,
            "member_count":len(members),"items":items,"total":sum(i["subtotal"] for i in items),
            "order_id":order.order_id if order else None,"order_status":order.status if order else None}


def listing(commerce,uid):
    with commerce.db() as db:
        ids=[r[0] for r in db.execute("SELECT g.id FROM food_groups g JOIN group_members m ON g.id=m.gid WHERE m.uid=? ORDER BY g.created DESC LIMIT 20",(uid,))]
    return [view(commerce,uid,gid) for gid in ids]


def prepare(commerce,uid,gid):
    with commerce.db(True) as db:
        g=_group(db,gid,uid,True)
        if g["closed"]:
            raise Problem("This group is closed")
        binding=db.execute("SELECT gid FROM group_checkouts WHERE uid=?",(uid,)).fetchone()
        if db.execute("SELECT 1 FROM cart WHERE uid=?",(uid,)).fetchone() and (not binding or binding[0]!=gid):
            raise Problem("Clear your personal cart before preparing a group order")
        quantities=_validate(commerce,db,g)
        if not quantities:
            raise Problem("Group draft is empty")
        db.execute("DELETE FROM cart WHERE uid=?",(uid,))
        for dish_id,q in quantities.items():
            db.execute("INSERT INTO cart VALUES (?,?,?)",(uid,dish_id,q))
        db.execute("INSERT OR REPLACE INTO group_checkouts VALUES (?,?,?)",(uid,gid,g["version"]))
        commerce._validate_cart(db,uid)
        commerce._bump(db,uid)
        return commerce._cart(db,uid)


def validate_checkout(commerce,db,uid,cart):
    binding=db.execute("SELECT * FROM group_checkouts WHERE uid=?",(uid,)).fetchone()
    if not binding:
        return
    g=_group(db,binding["gid"],uid,True)
    if g["closed"] or g["version"]!=binding["version"]:
        raise Problem("Group draft changed. Prepare it again before confirming.","stale_group",409)
    expected=_validate(commerce,db,g)
    if dict(expected)!={i.dish.id:i.quantity for i in cart.items}:
        raise Problem("Group checkout quantities changed. Prepare the draft again.","stale_group",409)


def finish_checkout(db,uid,order_id):
    binding=db.execute("SELECT gid FROM group_checkouts WHERE uid=?",(uid,)).fetchone()
    if binding:
        db.execute("UPDATE food_groups SET closed=1,order_id=? WHERE id=?",(order_id,binding[0]))
        db.execute("DELETE FROM group_checkouts WHERE uid=?",(uid,))


def close(commerce,uid,gid):
    with commerce.db(True) as db:
        g=_group(db,gid,uid,True)
        db.execute("UPDATE food_groups SET closed=1 WHERE id=?",(gid,))
        _change(commerce,db,g)
    return view(commerce,uid,gid)
