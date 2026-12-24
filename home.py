"""The family's side of the book: one list on every phone in the house, standing orders, "tell me when it is back", and what they thought of an order."""
import re
from datetime import timedelta

import store
from store import Bad, need, now, number, one, rows, text, today


def family(c, b):
    k = one(c, "select * from customers where token=?", str(b.get("me")))
    if not k:
        raise Bad("Ask the shop for the link to your page.")
    return k


def fridge(b):
    """One list for the whole family. Each phone sends the lines it changed and gets the list back; the last change of a line wins."""
    with store.db() as c:
        k, t = family(c, b), now().timestamp()
        for x in list(b.get("lines") or [])[:150]:
            i = str(x.get("id"))
            if not re.fullmatch(r"[\w-]{6,40}", i):
                continue
            key = x.get("key") if re.fullmatch(r"\d+(b\d+)?", str(x.get("key"))) else None
            c.execute("insert or replace into fridge values(?,?,?,?,?,?,?)", (k["id"], i, text(x.get("w"), 120), key, number(x.get("qty") or 1, high=99_000), int(bool(x.get("gone"))), t))
        c.execute("delete from fridge where customer=? and gone=1 and t<?", (k["id"], t - 7 * 86400))
        if one(c, "select count(*) n from fridge where customer=? and gone=0", k["id"])["n"] > 150:
            raise Bad("That list is very long. Send a part of it first.")
        return {"lines": rows(c, "select id, w, key, qty from fridge where customer=? and gone=0 order by t, rowid", k["id"])}


def standing(b):
    """The same thing on the same days, such as milk every morning."""
    with store.db() as c:
        k, do = family(c, b), b.get("do")
        if do == "add":
            i = one(c, "select * from items where id=? and active=1", int(b.get("item") or 0))
            days = "".join(d for d in "0123456" if d in str(b.get("days", "")))
            if not i or not days:
                raise Bad("Pick an item and at least one day.")
            if one(c, "select count(*) n from standing where customer=?", k["id"])["n"] >= 30:
                raise Bad("That is a lot of standing orders. Remove one first.")
            rnd = need(c, "rounds", b["round"], "round")["id"] if b.get("round") else None
            c.execute("insert into standing(customer,item,qty,days,round,made) values(?,?,?,?,?,?)", (k["id"], i["id"], max(1, number(b.get("qty") or 1, high=99_000)), days, rnd, str(today())))
        elif do == "drop":
            c.execute("delete from standing where id=? and customer=?", (int(b["id"]), k["id"]))
        elif do == "away":
            day = store.expiry(b.get("until"))
            c.execute("update standing set away=? where customer=?", (day, k["id"]))
        return store.household(c, one(c, "select * from customers where id=?", k["id"]))


def make_standing():
    """In the evening: tomorrow's standing orders become real orders, one for each family and round. Returns what the family should hear."""
    day, told, groups, sent = today() + timedelta(1), [], {}, set()
    with store.db() as c:
        open_rounds = {(r["id"], r["day"]) for r in store.upcoming(c) if r["left"]}
        for s in rows(c, "select s.* from standing s join items i on i.id=s.item where i.active=1 and instr(s.days, ?) and (s.away is null or s.away<?) and s.made<?", str(day.weekday()), str(day), str(day)):
            groups.setdefault((s["customer"], s["round"] if (s["round"], str(day)) in open_rounds else None), []).append(s)
    for (cid, rnd), ss in [(g, ss) for g, ss in groups.items() for g in dict.fromkeys((g, (g[0], None)))]:
        if (cid, ss[0]["id"]) in sent:       # it went with its round; without one is the second try, when the round filled up meanwhile
            continue
        try:
            with store.db() as c:
                k = one(c, "select * from customers where id=?", cid)
                c.executemany("update standing set made=? where id=?", [(str(day), s["id"]) for s in ss])
                o = store.place({"name": k["name"], "phone": k["phone"], "address": k["address"] or "as known", "kind": "home", "pay": "khata" if k["credit"] else "cash", "round": rnd, "day": str(day), "note": f"Standing order for {day:%a %d %b}",
                                 "items": [{"key": str(s["item"]), "qty": s["qty"]} for s in ss]}, True, k)
            sent.add((cid, ss[0]["id"]))
            told.append((cid, o["token"], len(ss)))
        except Bad as e:             # one family's trouble must not stop the others
            print("standing order:", cid, e, flush=True)
    return told


def wait(b):
    with store.db() as c:
        k, i = family(c, b), need(c, "items", b.get("item"), "item")
        if b.get("on"):
            c.execute("insert or ignore into waits(customer,item,t) values(?,?,?)", (k["id"], i["id"], now().timestamp()))
        else:
            c.execute("delete from waits where customer=? and item=?", (k["id"], i["id"]))
    return {}


def came_back():
    """Families who asked for something that is on the shelf again. Each is told once; the line stays until the shop has written to them."""
    out = []
    with store.db() as c:
        for w in rows(c, "select w.customer, w.item, i.name from waits w join items i on i.id=w.item where w.told=0"):
            if store.on_shelf(c, w["item"]):
                c.execute("update waits set told=1 where customer=? and item=?", (w["customer"], w["item"]))
                out.append((w["customer"], w["name"]))
    return out


def verdict(b):
    """Stars and a few words after a delivery, or a complaint the shop has to answer."""
    with store.db() as c:
        o = one(c, "select * from orders where token=?", str(b.get("token")))
        if not o or o["status"] != "delivered":
            raise Bad("We can't find that order.")
        if (now().timestamp() - (o["done"] or 0)) > 14 * 86400:
            raise Bad("That order is too old. Please call the shop.")
        if b.get("trouble"):
            c.execute("update orders set trouble=? where id=?", (text(b["trouble"], 300, "what is wrong"), o["id"]))
            return {"id": o["id"], "trouble": True}
        c.execute("update orders set stars=?, said=? where id=?", (min(5, max(1, int(b.get("stars") or 0))), text(b.get("said"), 300) or None, o["id"]))
        return {"id": o["id"]}


def sorted_out(b):
    with store.db() as c:
        c.execute("update orders set trouble=null where id=?", (need(c, "orders", b.get("id"), "order")["id"],))
    return {}


def clean_away():
    """A pause that is over is taken away, and the keys of forms saved long ago."""
    with store.db() as c:
        c.execute("delete from written where t<?", (now().timestamp() - 7 * 86400,))
        c.execute("update standing set away=null where away<?", (str(today()),))
