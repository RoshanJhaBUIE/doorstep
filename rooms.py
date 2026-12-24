"""Where goods stand and which piece is which: store rooms, serial numbers, and the labels a weighing scale prints."""
import calendar
import re
from datetime import date, datetime

import store
from store import Bad, GOOD, much, need, now, one, rows, text, today


# ---- store rooms. A batch without a room stands in the shop.

def save_room(b):
    with store.db() as c:
        if b.get("remove"):
            r = need(c, "rooms", b.get("id"), "room")
            if one(c, "select 1 from batches where room=? and qty>0", r["id"]):
                raise Bad(f"There are still goods in {r['name']}. Move them first.")
            c.execute("update batches set room=null where room=?", (r["id"],))
            c.execute("delete from rooms where id=?", (r["id"],))
            return {}
        name = text(b.get("name"), 40, "the name")
        if one(c, "select 1 from rooms where name=? and id<>?", name, int(b.get("id") or 0)):
            raise Bad("There is already a room with that name.")
        if b.get("id"):
            c.execute("update rooms set name=? where id=?", (name, need(c, "rooms", b["id"], "room")["id"]))
        else:
            c.execute("insert into rooms(name) values(?)", (name,))
    return {}


def move(b):
    """From one room to another, what expires first goes first. The date and the cost go with the goods."""
    with store.db() as c:
        i, a, z = need(c, "items", b.get("item"), "item"), store.room(c, b.get("from")), store.room(c, b.get("to"))
        if a == z:
            raise Bad("Pick two different places.")
        left = qty = store.in_stock(b.get("qty"), i)
        if not qty:
            raise Bad("Write how many.")
        for x in rows(c, f"select * from batches where item=? and room is ? and {GOOD} order by expiry is null, expiry, id", i["id"], a, str(today())):
            n = min(left, x["qty"])
            c.execute("update batches set qty=qty-? where id=?", (n, x["id"]))
            there = one(c, "select id from batches where item=? and room is ? and expiry is ? and price is ? and cost is ? and qty>0", i["id"], z, x["expiry"], x["price"], x["cost"])
            if there:
                c.execute("update batches set qty=qty+? where id=?", (n, there["id"]))
            else:
                c.execute("insert into batches(item,qty,expiry,price,told,cost,room) values(?,?,?,?,?,?,?)", (i["id"], n, x["expiry"], x["price"], x["told"], x["cost"], z))
            left -= n
            if not left:
                return {"said": much(qty, i)}
        raise Bad(f"Only {much(qty - left, i)} of {i['name']} is there.")


# ---- serial numbers

def split(v):
    """As scanned or typed: one a line, or with commas."""
    out = [x for x in (text(x, 40) for x in (v if isinstance(v, list) else re.split(r"[\n,;]+", str(v or "")))) if x]
    if len({x.lower() for x in out}) < len(out):
        raise Bad("One serial number is there twice.")
    return out


def came(c, item, nos, purchase=None):
    """New pieces. A number that was sent back or broken may come in again."""
    for no in nos:
        old = one(c, "select id, gone from serials where item=? and no=?", item["id"], no)
        if old and not old["gone"]:
            raise Bad(f"{item['name']}: the serial number {no} is in the book already.")
        if old:
            c.execute("update serials set gone=null, line=null, ord=null, sold=null, purchase=?, t=? where id=?", (purchase, now().timestamp(), old["id"]))
        else:
            c.execute("insert into serials(item,no,t,purchase) values(?,?,?,?)", (item["id"], no, now().timestamp(), purchase))


def sell(c, line, nos):
    """Writes the numbers on a line of a bill. A piece from before the app gets its first line here."""
    item = need(c, "items", line["item"], "item")
    if len(nos) > line["qty"]:
        raise Bad(f"{item['name']}: more serial numbers than pieces.")
    c.execute("update serials set line=null, ord=null, sold=null where line=?", (line["id"],))
    for no in nos:
        x = one(c, "select s.*, o.no bill from serials s left join orders o on o.id=s.ord where s.item=? and s.no=?", item["id"], no)
        if x and x["ord"]:
            raise Bad(f"{item['name']}: {no} was sold already, on bill {x['bill'] or x['ord']}.")
        if x and x["gone"]:
            raise Bad(f"{item['name']}: {no} is not in the shop any more.")
        if not x:
            came(c, item, [no])
        c.execute("update serials set line=?, ord=?, sold=? where item=? and no=?", (line["id"], line["ord"], one(c, "select done from orders where id=?", line["ord"])["done"] or now().timestamp(), item["id"], no))


def leave(c, item, held, nos, qty, of, why):
    """Which pieces go: the ones named, or all when everything goes that is still there (of). why None puts them back on the shelf."""
    have = {x["no"].lower(): x for x in held}
    if not have:
        return
    if not nos and qty == of:
        nos = [x["no"] for x in held]
    elif len(nos) != qty or any(n.lower() not in have for n in nos):
        raise Bad(f"{item}: say which serial numbers. It can be " + ", ".join(x["no"] for x in held[:8]) + ". If one is missing, write it on the bill first.")
    c.executemany("update serials set line=null, ord=null, sold=null, gone=? where id=?", [(why, have[n.lower()]["id"]) for n in nos])


def save_serials(b):
    """do add: pieces that are in the shop. do line: the numbers of a line on a bill. do drop: a number written by mistake."""
    with store.db() as c:
        if b.get("do") == "line":
            line = need(c, "lines", b.get("id"), "line")
            o = need(c, "orders", line["ord"], "bill")
            if not line["item"] or o["status"] not in ("accepted", "out", "delivered") or o["kind"] == "return":
                raise Bad("Serial numbers go on a bill or an accepted order.")
            sell(c, line, split(b.get("nos")))
        elif b.get("do") == "drop":
            if not c.execute("delete from serials where id=? and ord is null", (int(b["id"]),)).rowcount:
                raise Bad("That piece is sold. Its number stays on the bill.")
        else:
            nos = split(b.get("nos"))
            if not nos:
                raise Bad("Write or scan the numbers first.")
            came(c, need(c, "items", b.get("item"), "item"), nos)
    return {}


def until(sold, months):
    """The last day of a warranty."""
    d = datetime.fromtimestamp(sold, store.TZ).date()
    y, m = divmod(d.month - 1 + months, 12)
    return str(date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1])))


PIECES = "select s.*, i.name, i.unit, i.warranty, o.no bill, o.name who, o.phone from serials s join items i on i.id=s.item left join orders o on o.id=s.ord"


def look(c, no):
    """A scanned number -> the piece, where it is, and until when it is under warranty."""
    x = one(c, PIECES + " where s.no=? order by s.id desc", no)
    if not x:
        return None
    return {k: x[k] for k in ("id", "item", "no", "name", "unit", "ord", "bill", "who", "phone", "sold", "gone")} | {"until": until(x["sold"], x["warranty"]) if x["sold"] and x["warranty"] else None}


def report(c, a, b):
    day = lambda t: str(datetime.fromtimestamp(t, store.TZ).date()) if t else ""  # noqa: E731
    out = rows(c, PIECES + " order by s.sold is not null, s.sold desc, s.t desc")
    return [("Serial number", "text"), ("Item", "text"), ("Came in", "date"), ("Sold", "date"), ("Bill", "text"), ("To", "text"), ("Warranty until", "date")], [
        [x["no"], f"{x['name']} {x['unit']}".strip(), day(x["t"]), day(x["sold"]) or "", x["bill"] or {"back": "went back", "broken": "broken"}.get(x["gone"], "in the shop"), x["who"] or "", until(x["sold"], x["warranty"]) if x["sold"] and x["warranty"] else ""] for x in out]


def by_room(c, a, b):
    out = rows(c, "select coalesce(r.name,'The shop') room, i.name, i.unit, i.loose, sum(b.qty) n, sum(amt(coalesce(b.cost,i.cost),b.qty,case i.loose when 1 then 1000 else 1 end)) paid from batches b join items i on i.id=b.item left join rooms r on r.id=b.room where b.qty>0 group by b.room, i.id order by b.room is not null, room, i.name")
    return [("Where", "text"), ("Item", "text"), ("Pack", "text"), ("There", "text"), ("You paid", "money")], [[x["room"], x["name"], x["unit"], much(x["n"], x), x["paid"]] for x in out]


# ---- the label a weighing scale prints: 21 IIIII WWWWW C, with the item's number on the scale and the weight in grams or the price in paise

def label(c, code):
    s = store.settings(c)
    if not s["scale"] or not re.fullmatch(s["scale_flag"] + r"\d{11}", code):
        return None
    if sum(int(d) * (3 if n % 2 else 1) for n, d in enumerate(code)) % 10:
        raise Bad("That label was not read well. Scan it again.")
    i = one(c, "select id, price from items where plu=? and active=1 and loose=1", int(code[2:7]))
    if not i:
        raise Bad(f"No item has the number {int(code[2:7])} on the scale. Write it on the item first.")
    n = int(code[7:12])
    if s["scale"] == "price":
        if not i["price"]:
            raise Bad("Write a price for this item first.")
        n = (2 * n * 1000 + i["price"]) // (2 * i["price"])
    if not n:
        raise Bad("That label has no weight on it.")
    return {"written": code, "item": i["id"], "qty": n}
