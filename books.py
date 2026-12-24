"""The counter and the books: bills, returns, estimates, purchases, money in and out, and the reports made from them.

A counter bill is an order that is delivered at once, so stock, khata, habits and reports have one source. Prices include GST, as on the pack.
"""
import csv
import io
import json
import re
import statistics
import zipfile
from datetime import date, datetime, timedelta

import bank
import rooms
import store
from store import Bad, amt, cash_book, need, number, now, one, paise, rows, text, today

WAYS = ("cash", "upi", "card", "bank")             # card: money the card or payment company still holds, also from online payments
SPENT = ("Rent", "Electricity", "Wages", "Transport", "Tea and food", "Repairs", "Packing", "Other")


def moment(day, plus=0):
    return datetime.combine(date.fromisoformat(day) + timedelta(plus), datetime.min.time(), store.TZ).timestamp()


def customer(c, b):
    """The family on the bill: known by id, or by number. Nobody is fine too."""
    if b.get("customer"):
        return need(c, "customers", b["customer"], "family")
    if not str(b.get("phone") or "").strip():
        return None
    k = one(c, "select * from customers where phone=?", store.phone(b["phone"]))
    return k or store.find_household(c, store.phone(b["phone"]), text(b.get("name"), 60, "the name"), "", None, None, True)[0]


# ---- bills

def bill(b):
    """A sale at the counter, or an estimate. The goods are in the customer's hand, so a wrong stock count never stops it."""
    guess, key = b.get("kind") == "estimate", text(b.get("key"), 64)
    with store.db() as c:
        done = one(c, "select id from orders where key=?", key) if key else None
        if done:                      # sent twice over a bad line
            return whole(c, done["id"])
        k, s, lines, goods, nos = customer(c, b), store.settings(c), [], 0, []
        for x in list(b.get("lines") or [])[:300]:
            if x.get("item"):
                i = need(c, "items", x["item"], "item")
                per, qty, batch = 1000 if i["loose"] else 1, number(x.get("qty"), high=1_000_000), None
                if x.get("batch"):
                    batch = one(c, "select id, price from batches where id=? and item=? and price is not null", int(x["batch"]), i["id"])
                price = paise(x["price"]) if str(x.get("price") or "").strip() else batch["price"] if batch else store.rate(i, qty)
                if i["mrp"] and price > i["mrp"]:
                    raise Bad(f"{i['name']}: the price is above the MRP.")
                line = (i["id"], batch and batch["id"], i["name"], i["unit"], price, qty, per, i["gst"], i["hsn"])
            else:
                price, qty, per = paise(x.get("price")), number(x.get("qty") or 1, high=10_000), 1
                line = (None, None, text(x.get("name"), 80) or "Other goods", "", price, qty, per, 0, "")
            if qty:
                lines.append(line)
                nos.append(rooms.split(x.get("serials")) if line[0] else [])
                goods += amt(price, qty, per)
        if not lines:
            raise Bad("The bill is empty.")
        off = paise(b.get("disc") or 0, "the discount")
        spend = min(store.points_of(c, k["id"]), goods) if k and b.get("points") and not guess else 0
        if off + spend > goods:
            raise Bad("The discount is more than the bill.")
        due = goods - off - spend
        due, disc = (due + 50) // 100 * 100, goods - (due + 50) // 100 * 100      # a bill is in whole rupees
        t = now().timestamp()
        oid = c.execute("insert into orders(token,key,customer,status,kind,pay,name,phone,address,note,known,created,changed,done,goods,disc,points,no,by,there) values(?,?,?,?,?,'cash',?,?,?,?,1,?,?,?,?,?,?,?,?,?)",
                        (store.secrets.token_urlsafe(18), key or None, k and k["id"], "estimate" if guess else "delivered", "estimate" if guess else "counter", k["name"] if k else "", (k["phone"] if k else "") or "", k["address"] if k else "", text(b.get("note"), 200), t, t,
                         None if guess else t, goods, disc, spend, store.next_no(c, "E" if guess else ""), store.by(), store.supplied_to(k, "counter"))).lastrowid
        c.executemany(f"insert into lines(ord,item,batch,name,unit,price,qty,per,gst,hsn) values({oid},?,?,?,?,?,?,?,?,?)", lines)
        if not guess:
            for x, mine in zip(rows(c, "select * from lines where ord=? order by id", oid), nos, strict=True):
                if x["item"]:
                    store.take(c, x, short=True)
                    rooms.sell(c, x, mine)
            settle(c, oid, k, due, b, s)
            if spend:
                c.execute("insert into points values(?,?,?,?)", (k["id"], t, -spend, oid))
            store.earn_points(c, k and k["id"], due, oid)
        return whole(c, oid)


def settle(c, oid, k, due, b, s):
    """How it was paid: a part by UPI, by card, in the khata, the rest in cash."""
    upi, card, khata = paise(b.get("upi") or 0, "the UPI part"), paise(b.get("card") or 0, "the card part"), paise(b.get("khata") or 0, "the khata part")
    cash = due - upi - card - khata
    if cash < 0:
        raise Bad(f"That is more than the bill of ₹{due / 100:g}.")
    if khata:
        if not k:
            raise Bad("Say whose khata it is.")
        store.lend(c, k, khata, oid)
    name = k["name"] if k else ""
    cash_book(c, upi, "upi", "sale", name, ref=oid)
    cash_book(c, card, "card", "sale", name, ref=oid)
    cash_book(c, cash, "cash", "sale", name, ref=oid)
    most = max((cash, "cash"), (upi, "upi"), (card, "card"), (khata, "khata"))[1]
    c.execute("update orders set pay=? where id=?", (most, oid))


def whole(c, oid):
    """Everything a printed bill shows."""
    o = need(c, "orders", oid, "bill")
    s, k = store.settings(c), one(c, "select gstin from customers where id=?", o["customer"] or 0)
    out = {x: o[x] for x in ("id", "no", "token", "status", "kind", "pay", "name", "phone", "address", "goods", "fee", "disc", "points", "created", "done", "note", "by", "customer")}
    out |= {"due": o["goods"] + o["fee"] - o["disc"], "gstin": k["gstin"] if k else "", "lines": rows(c, "select id, item, name, unit, price, qty, per, gst, hsn from lines where ord=?", oid),
            "paid": rows(c, "select way, amount from money where ref=? and what in ('sale','refund')", oid), "khata": one(c, "select coalesce(sum(amount),0) n from ledger where ord=? and what in ('order','return')", oid)["n"], "tax": by_rate(taxed(c, "o.id=?", oid)), "online": min(o["paid"], o["goods"] + o["fee"] - o["disc"]),
            "papers": one(c, "select irn, ack, ack_day, qr, ewb, ewb_day, trip from papers where ord=?", oid), "parcel": one(c, "select courier, awb, link, status from parcels where ord=? and awb<>''", oid)}
    for x in out["lines"]:
        i = one(c, "select serial, warranty from items where id=?", x["item"] or 0) or {"serial": 0, "warranty": 0}
        x |= {"serial": i["serial"], "serials": [n["no"] for n in rows(c, "select no from serials where line=? order by id", x["id"])], "until": rooms.until(o["done"], i["warranty"]) if i["warranty"] and o["done"] and o["kind"] != "return" else None}
    out["title"] = {"return": "Credit note", "estimate": "Estimate"}.get(o["kind"]) or {"none": "Bill", "composition": "Bill of supply"}.get(s["gst"]) or ("Tax invoice" if any(x["gst"] for x in out["lines"]) else "Bill of supply")
    return out


def take_back(b):
    """Goods that come back: a credit note with the same prices, and the money returned or taken off the khata. Points and commission go back in the same share.
    Each return is counted from the start of the bill, so ten returns of one toffee give back what one return of ten does."""
    with store.db() as c:
        o = need(c, "orders", b["id"], "bill")
        if o["status"] != "delivered" or o["kind"] == "return":
            raise Bad("Only goods from a finished bill can come back.")
        mine, lines, goods, shelf = {x["id"]: x for x in rows(c, "select * from lines where ord=?", o["id"])}, [], 0, []
        cut, want = 0, {}
        named = {int(x["id"]): rooms.split(x.get("serials")) for x in list(b.get("lines") or [])}
        for x in list(b.get("lines") or []):
            want[int(x["id"])] = want.get(int(x["id"]), 0) + number(x.get("qty"), high=1_000_000)
        for line, qty in want.items():
            old = mine.get(line)
            if not old or not qty:
                continue
            before = -one(c, "select coalesce(sum(l.qty),0) n from lines l join orders r on r.id=l.ord where r.back=? and l.was=?", o["id"], str(old["id"]))["n"]
            if qty > old["qty"] - before:
                raise Bad(f"{old['name']}: only {old['qty'] - before} of this bill can come back.")
            lines.append((old["item"], old["name"], old["unit"], old["price"], -qty, old["per"], old["gst"], old["hsn"], -round(old["cost"] * qty / old["qty"]), str(old["id"]), old["cut"]))
            rooms.leave(c, old["name"], rows(c, "select id, no from serials where line=? order by id", old["id"]), named[line], qty, old["qty"] - before, None if b.get("shelf") else "broken")
            goods += amt(old["price"], qty, old["per"])
            cut += amt(old["cut"], qty, old["per"])
            if old["item"] and b.get("shelf"):
                shelf.append((old["item"], qty, one(c, "select min(expiry) d from picks where line=?", old["id"])["d"], round(old["cost"] * old["per"] / old["qty"])))
        if not lines:
            raise Bad("Say what came back.")
        had = one(c, "select -coalesce(sum(goods),0) goods, -coalesce(sum(goods-disc),0) due, -(select coalesce(sum(amt(l.cut,l.qty,l.per)),0) from lines l join orders r on r.id=l.ord where r.back=?) cut from orders where back=?", o["id"], o["id"])
        paid, t = o["goods"] - o["disc"], now().timestamp()
        share = lambda n: round(n * (had["goods"] + goods) / o["goods"]) - round(n * had["goods"] / o["goods"]) if o["goods"] else 0  # noqa: E731
        upto = min(paid, (paid * (had["goods"] + goods) // o["goods"] + 50) // 100 * 100) if o["goods"] else 0
        due = max(0, upto - had["due"] - had["cut"] - cut)
        disc = goods - due
        way = b.get("way") if b.get("way") in ("cash", "upi", "card", "khata") else "cash"
        if way == "khata" and not o["customer"]:
            raise Bad("There is no family on this bill. Give the money back in cash or by UPI.")
        rid = c.execute("insert into orders(token,customer,status,kind,pay,name,phone,address,known,created,changed,done,goods,disc,no,by,back,affiliate,commission,there) values(?,?,'delivered','return',?,?,?,?,1,?,?,?,?,?,?,?,?,?,?,?)",
                        (store.secrets.token_urlsafe(18), o["customer"], way, o["name"], o["phone"], o["address"], t, t, t, -goods, -disc, store.next_no(c, "R"), store.by(), o["id"], o["affiliate"], -share(o["commission"]), o["there"])).lastrowid
        c.executemany(f"insert into lines(ord,item,name,unit,price,qty,per,gst,hsn,cost,was,cut) values({rid},?,?,?,?,?,?,?,?,?,?,?)", lines)
        c.executemany("insert into batches(item,qty,expiry,cost) values(?,?,?,?)", shelf)
        points = share(one(c, "select coalesce(sum(n),0) n from points where ord=?", o["id"])["n"])
        if points:
            c.execute("insert into points values(?,?,?,?)", (o["customer"], t, -points, rid))
        if not b.get("shelf"):          # broken or spoiled: it came back but cannot be sold
            for x in lines:
                if x[0]:
                    c.execute("insert into losses values(?,?,?,?,'broken',?)", (t, x[0], -x[4], -x[8], store.by()))
        if way == "khata":
            c.execute("insert into ledger(customer,t,amount,what,ord) values(?,?,?,'return',?)", (o["customer"], t, -due, rid))
        else:
            cash_book(c, -due, way, "refund", o["name"], ref=rid)
        c.execute("update orders set trouble=null where id=?", (o["id"],))
        return whole(c, rid)


def void(b):
    """A bill that was written by mistake. Its number stays used, as the tax rules want."""
    with store.db() as c:
        o = need(c, "orders", b["id"], "bill")
        if o["status"] != "delivered" or o["kind"] != "counter":
            raise Bad("Only a counter bill can be cancelled. For a delivered order, take the goods back.")
        if one(c, "select 1 from orders where back=?", o["id"]):
            raise Bad("Goods of this bill came back already.")
        store.put_back(c, o["id"])
        c.execute("delete from ledger where ord=?", (o["id"],))
        store.undo_points(c, o["id"])
        for m in rows(c, "select * from money where ref=? and what='sale'", o["id"]):
            cash_book(c, -m["amount"], m["way"], "refund", o["name"], f"bill {o['no']} cancelled", o["id"])
        store.move(c, o, "cancelled")
    return {}


# ---- suppliers

def supplier(c, b):
    if b.get("supplier"):
        return need(c, "suppliers", b["supplier"], "supplier")["id"]
    name = text(b.get("name"), 80, "the supplier")
    s = one(c, "select id from suppliers where name=?", name)
    return s["id"] if s else c.execute("insert into suppliers(name,phone,gstin) values(?,?,?)", (name, text(b.get("phone"), 20), store.gstin(b.get("gstin")))).lastrowid


def save_supplier(b):
    if b.get("do") == "pay" and b.get("way") == "cheque":
        return bank.write({**b, "kind": "supplier"})
    with store.db() as c:
        if b.get("do") == "pay":
            s, n = need(c, "suppliers", b["id"], "supplier"), paise(b.get("amount"), "the amount")
            c.execute("insert into sledger(supplier,t,amount,what) values(?,?,?,'paid')", (s["id"], now().timestamp(), -n))
            cash_book(c, -n, b.get("way") if b.get("way") in WAYS else "cash", "supplier", s["name"], ref=s["id"])
        elif b.get("id"):
            c.execute("update suppliers set name=?, phone=?, gstin=? where id=?", (text(b.get("name"), 80, "the name"), text(b.get("phone"), 20), store.gstin(b.get("gstin")), int(b["id"])))
        else:
            i = supplier(c, b)
            if str(b.get("due") or "").strip():
                c.execute("insert into sledger(supplier,t,amount,what) values(?,?,?,'due')", (i, now().timestamp(), paise(b["due"], "the due")))
    return {}


def supplier_page(i):
    with store.db() as c:
        s = need(c, "suppliers", i, "supplier")
        ps = rows(c, "select * from purchases where supplier=? order by id desc limit 50", s["id"])
        for p in ps:
            p["lines"] = rows(c, "select l.rowid id, l.*, i.loose, (select count(*) from serials s where s.purchase=l.purchase and s.item=l.item and s.ord is null and s.gone is null) serials from plines l left join items i on i.id=l.item where l.purchase=?", p["id"])
        return {**s, "due": one(c, "select coalesce(sum(amount),0) n from sledger where supplier=?", s["id"])["n"], "purchases": ps, "ledger": rows(c, "select t, amount, what from sledger where supplier=? order by id desc limit 50", s["id"])}


def buy(b):
    """A delivery from a supplier: stock goes up with its cost and expiry, and the supplier is owed what was not paid at once."""
    with store.db() as c:
        sid, day = supplier(c, b), store.expiry(b.get("day")) or str(today())
        no = text(b.get("no"), 40)
        if no and one(c, "select 1 from purchases where supplier=? and no=? and kind='bill'", sid, no):
            raise Bad(f"Bill {no} of this supplier is in the book already.")
        lines, total, nos, where = [], 0, [], store.room(c, b.get("room"))
        for n, x in enumerate(list(b.get("lines") or [])[:300], 1):
            if x.get("item"):
                i = need(c, "items", x["item"], "item")
            elif text(x.get("new"), 80):
                i = need(c, "items", c.execute("insert into items(name,unit,price,gst,hsn,mrp) values(?,?,?,?,?,?)", (text(x["new"], 80), text(x.get("unit"), 30), paise(x.get("price"), f"the selling price on line {n}"), float(x.get("gst") or 0), text(x.get("hsn"), 8), paise(x["mrp"], "the MRP") if x.get("mrp") else None)).lastrowid, "item")
            else:
                continue
            qty, cost = store.in_stock(x.get("qty"), i, f"the quantity on line {n}"), paise(x.get("total"), f"the amount on line {n}")
            if not qty:
                continue
            per, end = 1000 if i["loose"] else 1, store.expiry(x.get("expiry"))
            each = round(cost * per / qty)
            c.execute("insert into batches(item,qty,expiry,cost,room) values(?,?,?,?,?)", (i["id"], qty, end, each, where))
            mine = rooms.split(x.get("serials"))
            if mine and len(mine) != qty:
                raise Bad(f"{i['name']}: {len(mine)} serial numbers for {store.much(qty, i)} pieces.")
            nos.append((i, mine))
            c.execute("update items set cost=? where id=?", (each, i["id"]))
            if x.get("item") and str(x.get("price") or "").strip():
                price = paise(x["price"])
                if i["mrp"] and price > i["mrp"]:
                    raise Bad(f"{i['name']}: the price is above the MRP.")
                c.execute("update items set price=? where id=?", (price, i["id"]))
            lines.append((i["id"], i["name"], i["unit"], per, qty, cost, i["gst"], i["hsn"], end))
            total += cost
        if not lines:
            raise Bad("Write at least one line.")
        t = now().timestamp()
        pid = c.execute("insert into purchases(supplier,no,day,due,total,t,by) values(?,?,?,?,?,?,?)", (sid, no, day, store.expiry(b.get("due")), total, t, store.by())).lastrowid
        c.executemany(f"insert into plines(purchase,item,name,unit,per,qty,cost,gst,hsn,expiry) values({pid},?,?,?,?,?,?,?,?,?)", lines)
        for i, mine in nos:
            rooms.came(c, i, mine, pid)
        c.execute("insert into sledger(supplier,t,amount,what,ref) values(?,?,?,'bill',?)", (sid, t, total, pid))
        paid = paise(b.get("paid") or 0, "what you paid")
        if paid:
            c.execute("insert into sledger(supplier,t,amount,what,ref) values(?,?,?,'paid',?)", (sid, t, -paid, pid))
            cash_book(c, -paid, b.get("way") if b.get("way") in WAYS else "cash", "supplier", one(c, "select name from suppliers where id=?", sid)["name"], ref=sid)
        return {"id": pid, "supplier": sid, "total": total}


def send_back(b):
    """Goods that go back to the supplier, for example because they expire. What is owed goes down."""
    with store.db() as c:
        p = need(c, "purchases", b["id"], "purchase")
        x = one(c, "select rowid id, * from plines where rowid=? and purchase=?", int(b["line"]), p["id"])
        if not x or p["kind"] != "bill":
            raise Bad("That line is gone.")
        i = need(c, "items", x["item"], "item")
        qty = store.in_stock(b.get("qty"), i)
        most = x["qty"] + one(c, "select coalesce(sum(qty),0) n from plines where back=?", x["id"])["n"]
        if not 0 < qty <= most:
            raise Bad(f"Only {store.much(most, i)} of this line can still go back.")
        left = qty
        for s in rows(c, "select * from batches where item=? and qty>0 order by expiry is not ?, expiry is null, expiry", i["id"], x["expiry"]):
            n = min(left, s["qty"])
            c.execute("update batches set qty=qty-? where id=?", (n, s["id"]))
            left -= n
        if left:
            raise Bad(f"Only {store.much(qty - left, i)} is on the shelf.")
        rooms.leave(c, i["name"], rows(c, "select id, no from serials where item=? and purchase=? and ord is null and gone is null order by id", i["id"], p["id"]), rooms.split(b.get("serials")), qty, most, "back")
        cost, t = round(x["cost"] * qty / x["qty"]), now().timestamp()
        pid = c.execute("insert into purchases(supplier,no,day,total,kind,t,by) values(?,?,?,?,'return',?,?)", (p["supplier"], p["no"], str(today()), -cost, t, store.by())).lastrowid
        c.execute("insert into plines(purchase,item,name,unit,per,qty,cost,gst,hsn,expiry,back) values(?,?,?,?,?,?,?,?,?,?,?)", (pid, i["id"], x["name"], x["unit"], x["per"], -qty, -cost, x["gst"], x["hsn"], x["expiry"], x["id"]))
        c.execute("insert into sledger(supplier,t,amount,what,ref) values(?,?,?,'return',?)", (p["supplier"], t, -cost, pid))
    return {}


# ---- money

def save_money(b):
    """Money that is not a sale: spent, other income, taken home, put in, moved between the drawer and the bank. What the card company keeps for itself is a cost."""
    way = b.get("way") if b.get("way") in WAYS else "cash"
    n, what, note = paise(b.get("amount"), "the amount"), b.get("what"), text(b.get("note"), 120)
    if not n:
        raise Bad("Write the amount.")
    with store.db() as c:
        if what == "spent":
            cash_book(c, -n, way, "spent", text(b.get("who"), 40) or "Other", note)
        elif what == "income":
            cash_book(c, n, way, "income", text(b.get("who"), 40) or "Other", note)
        elif what in ("own", "put"):
            cash_book(c, -n if what == "own" else n, way, "own", "", note)
        elif what == "move" and b.get("to") in WAYS and b["to"] != way:
            cash_book(c, -n, way, "move", f"to {b['to']}", note)
            cash_book(c, n, b["to"], "move", f"from {way}", note)
            cash_book(c, -paise(b.get("fee") or 0, "the fee"), way, "spent", "Card and online fees", note)
        else:
            raise Bad("Pick what the money was for.")
    return {}


def drawer(c, way="cash"):
    return one(c, "select coalesce(sum(amount),0) n from money where way=?", way)["n"]


def count_cash(b):
    """Closing the day: what is really in the drawer. The difference is written down, not hidden."""
    with store.db() as c:
        real, book = paise(b.get("amount"), "what is in the drawer"), drawer(c)
        c.execute("insert into money(t,amount,way,what,note,ref,by) values(?,?,'cash','count',?,?,?)", (now().timestamp(), real - book, text(b.get("note"), 120), real, store.by()))
        return {"book": book, "real": real, "gap": real - book}


def day_page(day):
    """One day as one page of the book: what came in on the left, what went out on the right."""
    a, b = moment(day), moment(day, 1)
    with store.db() as c:
        sales = rows(c, "select id, no, kind, name, pay, goods+fee-disc due, done t, by, (select count(*) from lines where ord=orders.id) n, (select group_concat(name, ', ') from (select name from lines where ord=orders.id limit 3)) what from orders where done>=? and done<? and status in ('delivered','cancelled') order by done", a, b)
        money = rows(c, "select id, t, amount, way, what, who, note, ref, by from money where t>=? and t<? order by t", a, b)
        got = {w: sum(m["amount"] for m in money if m["way"] == w and m["what"] in ("sale", "refund")) for w in WAYS}
        closed = next((m for m in reversed(money) if m["what"] == "count"), None)
        return {"day": day, "sales": sales, "got": got, "money": [m for m in money if m["what"] not in ("sale", "refund", "count")], "ways": {w: sum(m["amount"] for m in money if m["way"] == w and m["what"] != "count") for w in WAYS},
                "khata": one(c, "select coalesce(sum(amount),0) n from ledger where t>=? and t<? and what in ('order','return')", a, b)["n"], "drawer": drawer(c), "bought": rows(c, "select p.id, p.total, p.kind, p.t, s.name, s.id supplier from purchases p join suppliers s on s.id=p.supplier where p.t>=? and p.t<? order by p.t", a, b),
                "closed": closed and {"t": closed["t"], "gap": closed["amount"], "real": closed["ref"], "by": closed["by"]}}


def ahead(c, days=14):
    """An estimate of the cash in the next two weeks: an average weekday, supplier bills on their due day, and costs that come back every month."""
    t = now().timestamp()
    first = one(c, "select min(t) t from money")["t"]
    if not first or t - first < 14 * 86400:
        return None
    weeks = min(6, int((t - first) / 604800))
    had = {}
    for m in rows(c, "select t, amount from money where t>? and what in ('sale','khata','refund','income')", moment(str(today()), -7 * weeks)):
        had.setdefault(datetime.fromtimestamp(m["t"], store.TZ).weekday(), []).append(m["amount"])
    owed = rows(c, "select s.id, s.name, coalesce(sum(l.amount),0) due, (select min(p.due) from purchases p where p.supplier=s.id and p.due>=?) day from suppliers s join sledger l on l.supplier=s.id group by s.id having due>0", str(today()))
    monthly = {}
    for m in rows(c, "select t, amount, who from money where what='spent' and t>?", t - 65 * 86400):
        monthly.setdefault(m["who"], []).append((datetime.fromtimestamp(m["t"], store.TZ).date(), -m["amount"]))
    left, out = sum(drawer(c, w) for w in WAYS), []
    for n in range(1, days + 1):
        d, goes = today() + timedelta(n), []
        sure = bank.coming(c, d)
        come = sum(had.get(d.weekday(), [])) // weeks + sum(n for _, n in sure if n > 0)
        goes += [{"who": who, "amount": -n} for who, n in sure if n < 0]
        for s in owed:
            if (s["day"] or str(today() + timedelta(7))) == str(d):
                goes.append({"who": s["name"], "amount": s["due"]})
        for who, xs in monthly.items():
            months = {x[0].month: x for x in xs}
            if len(xs) == len(months) == 2 and max(xs)[0].month != d.month and d.day == max(xs)[0].day:
                goes.append({"who": who, "amount": round(statistics.mean(x[1] for x in xs))})
        left += come - sum(g["amount"] for g in goes)
        out.append({"day": str(d), "in": come, "out": goes, "left": left})
    return out


# ---- tax

def taxed(c, where="1", *a):
    """Every sold line with its share of discount and delivery, split into value and tax. All lines of a bill add up to what was paid."""
    s, out, last = store.settings(c), [], None
    home = s["gstin"][:2]
    for x in rows(c, f"select l.name, l.item, l.price, l.qty, l.per, l.gst, l.hsn, l.unit, l.cost, o.id ord, o.no, o.kind, o.done, o.goods, o.goods+o.fee-o.disc due, o.name who, k.gstin, coalesce(o.there, substr(k.gstin,1,2)) there from lines l join orders o on o.id=l.ord left join customers k on k.id=o.customer where {where} order by o.id, l.id", *a):
        full = amt(x["price"], x["qty"], x["per"])
        if not last or last["ord"] != x["ord"]:
            spread = given = 0
        spread += full
        paid = (round(spread * x["due"] / x["goods"]) if x["goods"] else 0) - given
        given += paid
        rate = x["gst"] if s["gst"] == "regular" else 0
        tax = 2 * round(paid * rate / (100 + rate) / 2)          # CGST and SGST are always the same
        away = bool(home and x["there"] and x["there"] != home)
        last = {**x, "paid": paid, "rate": rate, "tax": tax, "value": paid - tax, "igst": tax if away else 0, "cgst": 0 if away else tax // 2, "sgst": 0 if away else tax // 2}
        out.append(last)
    return out


def by_rate(lines):
    out = {}
    for x in lines:
        r = out.setdefault(x["rate"], {"rate": x["rate"], "value": 0, "cgst": 0, "sgst": 0, "igst": 0, "tax": 0})
        for k in ("value", "cgst", "sgst", "igst", "tax"):
            r[k] += x[k]
    return [out[r] for r in sorted(out)]


# ---- reports: each gives columns and rows, one page shows them all

SOLD = "o.status='delivered' and o.done>=? and o.done<?"


def grouped(lines, key):
    out = {}
    for x in lines:
        g = out.setdefault(key(x), {"qty": 0, "value": 0, "cost": 0, "n": set(), "per": x["per"], "unit": x["unit"]})
        regular = x["rate"]
        g["qty"] += x["qty"]
        g["value"] += x["value"]
        g["cost"] += round(x["cost"] * 100 / (100 + regular))
        g["n"].add(x["ord"])
    return out


def say_qty(q, per, unit):
    return f"{q / 1000:g} {unit}" if per > 1 else str(q)


def r_days(c, a, b):
    g = grouped(taxed(c, SOLD, a, b), lambda x: str(datetime.fromtimestamp(x["done"], store.TZ).date()))
    return [("Day", "date"), ("Bills", "num"), ("Sold", "money"), ("Profit on goods", "money")], [[d, len(v["n"]), v["value"], v["value"] - v["cost"]] for d, v in sorted(g.items())]


def r_items(c, a, b):
    g = grouped(taxed(c, SOLD, a, b), lambda x: (x["name"], x["unit"]))
    return [("Item", "text"), ("Pack", "text"), ("Sold", "text"), ("Money", "money"), ("Profit", "money"), ("Margin", "pct")], sorted(([k[0], k[1], say_qty(v["qty"], v["per"], v["unit"]), v["value"], v["value"] - v["cost"], round(100 * (v["value"] - v["cost"]) / v["value"], 1) if v["value"] else 0] for k, v in g.items()), key=lambda r: -r[3])


def r_groups(c, a, b):
    of = {i["id"]: i["grp"] or "No group" for i in rows(c, "select id, grp from items")}
    g = grouped(taxed(c, SOLD, a, b), lambda x: of.get(x["item"], "Other goods"))
    return [("Group", "text"), ("Money", "money"), ("Profit", "money")], sorted(([k, v["value"], v["value"] - v["cost"]] for k, v in g.items()), key=lambda r: -r[1])


def r_people(c, a, b):
    g = grouped(taxed(c, SOLD, a, b), lambda x: x["who"] or "Without a name")
    return [("Family", "text"), ("Bills", "num"), ("Money", "money"), ("Profit", "money")], sorted(([k, len(v["n"]), v["value"], v["value"] - v["cost"]] for k, v in g.items()), key=lambda r: -r[2])


def r_bills(c, a, b):
    return [("Bill", "text"), ("Day", "date"), ("Name", "text"), ("Paid by", "text"), ("Discount", "money"), ("Total", "money"), ("Profit", "money"), ("Written by", "text")], [
        [o["no"], str(datetime.fromtimestamp(o["done"], store.TZ).date()), o["name"], o["pay"], o["disc"], o["due"], o["due"] - o["cost"], o["by"]] for o in
        rows(c, f"select o.no, o.done, o.name, o.pay, o.disc, o.by, o.goods+o.fee-o.disc due, (select coalesce(sum(cost),0) from lines where ord=o.id) cost from orders o where {SOLD} order by o.done desc", a, b)]


def r_hours(c, a, b):
    out = {}
    for o in rows(c, f"select o.done, o.goods+o.fee-o.disc due from orders o where {SOLD} and o.kind<>'return'", a, b):
        x = out.setdefault(datetime.fromtimestamp(o["done"], store.TZ).hour, [0, 0])
        x[0] += 1
        x[1] += o["due"]
    return [("Hour", "text"), ("Bills", "num"), ("Money", "money")], [[f"{h:02d}:00", *out[h]] for h in sorted(out)]


def r_staff(c, a, b):
    return [("Written by", "text"), ("Bills", "num"), ("Money", "money")], [list(x.values()) for x in rows(c, f"select case o.by when '' then 'Customers, online' else o.by end, count(*), sum(o.goods+o.fee-o.disc) from orders o where {SOLD} group by o.by order by 3 desc", a, b)]


def r_profit(c, a, b):
    sold = taxed(c, SOLD, a, b)
    sales, cost = sum(x["value"] for x in sold), sum(round(x["cost"] * 100 / (100 + x["rate"])) for x in sold)
    lost = one(c, "select coalesce(sum(cost),0) n from losses where t>=? and t<?", a, b)["n"]
    money = lambda what: one(c, "select coalesce(sum(amount),0) n from money where what=? and t>=? and t<?", what, a, b)["n"]  # noqa: E731
    spent = rows(c, "select who, -sum(amount) n from money where what='spent' and t>=? and t<? group by who order by 2 desc", a, b)
    ref = one(c, f"select coalesce(sum(o.commission),0) n from orders o where {SOLD}", a, b)["n"]
    para = -one(c, "select coalesce(sum(amount),0) n from ledger where what='para' and t>=? and t<?", a, b)["n"]
    charged = one(c, "select coalesce(sum(amount),0) n from ledger where what='charge' and t>=? and t<?", a, b)["n"]
    out = [["Sold, without GST", sales], ["What those goods cost you", -cost], ["Goods lost, broken or expired", -lost], *[[f"Spent: {x['who']}", -x["n"]] for x in spent], ["Referral commission", -ref], ["Para price given back", -para],
           ["Interest on loans", money("interest")], ["Other income", money("income")], ["Charged for bounced cheques", charged], ["Drawer short or over", sum(m["amount"] for m in rows(c, "select amount from money where what='count' and t>=? and t<? and id>(select min(id) from money where what='count')", a, b))]]
    out = [r for n, r in enumerate(out) if r[1] or n < 2]
    return [("", "text"), ("Amount", "money")], [*out, ["Left for you", sum(r[1] for r in out)]]


def r_spent(c, a, b):
    return [("Day", "date"), ("For", "text"), ("Note", "text"), ("From", "text"), ("Amount", "money")], [[str(datetime.fromtimestamp(m["t"], store.TZ).date()), m["who"], m["note"], m["way"], -m["amount"]] for m in rows(c, "select * from money where what='spent' and t>=? and t<? order by t desc", a, b)]


def r_cash(c, a, b):
    names = {"sale": "Sale", "refund": "Money given back", "khata": "Khata paid", "spent": "Spent", "supplier": "Supplier", "own": "Owner", "move": "Moved", "count": "Drawer counted", "referral": "Referrer", "income": "Other income", "loan": "Loan", "interest": "Interest on a loan"}
    left = {w: one(c, "select coalesce(sum(amount),0) n from money where way=? and t<?", w, a)["n"] for w in WAYS}
    out = []
    for m in rows(c, "select * from money where t>=? and t<? order by t", a, b):
        left[m["way"]] += m["amount"]
        out.append([datetime.fromtimestamp(m["t"], store.TZ).strftime("%Y-%m-%d"), names.get(m["what"], m["what"]), m["who"], m["way"], m["amount"], left[m["way"]]])
    return [("Day", "date"), ("What", "text"), ("Who", "text"), ("Where", "text"), ("Amount", "money"), ("Left there", "money")], out[::-1]


def r_stock(c, a, b):
    out = rows(c, "select i.name, i.unit, i.loose, i.price, i.cost, sum(b.qty) n, sum(amt(coalesce(b.cost,i.cost),b.qty,case i.loose when 1 then 1000 else 1 end)) paid from items i join batches b on b.item=i.id where b.qty>0 group by i.id order by paid desc, i.name")
    return [("Item", "text"), ("Pack", "text"), ("On the shelf", "text"), ("You paid", "money"), ("Selling price", "money")], [[x["name"], x["unit"], store.much(x["n"], x), x["paid"], amt(x["price"], x["n"], 1000 if x["loose"] else 1)] for x in out]


def r_sleeping(c, a, b):
    t = now().timestamp()
    out = rows(c, "select i.name, i.unit, i.loose, i.cost, sum(b.qty) n, (select max(t) from sold s where s.item=i.id and s.qty>0) last from items i join batches b on b.item=i.id where b.qty>0 group by i.id having last is null or last<? order by amt(i.cost,n,case i.loose when 1 then 1000 else 1 end) desc", t - 45 * 86400)
    return [("Item", "text"), ("Pack", "text"), ("On the shelf", "text"), ("Money asleep", "money"), ("Last sold", "date")], [[x["name"], x["unit"], store.much(x["n"], x), amt(x["cost"], x["n"], 1000 if x["loose"] else 1), str(datetime.fromtimestamp(x["last"], store.TZ).date()) if x["last"] else ""] for x in out]


def r_losses(c, a, b):
    why = {"count": "Count was wrong", "expired": "Expired", "broken": "Broken or spoiled"}
    return [("Day", "date"), ("Item", "text"), ("How many", "text"), ("Why", "text"), ("Cost", "money"), ("Written by", "text")], [[str(datetime.fromtimestamp(x["t"], store.TZ).date()), f"{x['name']} {x['unit']}", ("" if x["qty"] > 0 else "found ") + store.much(abs(x["qty"]), x), why.get(x["why"], x["why"]), x["cost"], x["by"]] for x in
                rows(c, "select l.*, i.name, i.unit, i.loose from losses l join items i on i.id=l.item where l.t>=? and l.t<? order by l.t desc", a, b)]


def r_dues(c, a, b):
    t = now().timestamp()
    out = rows(c, "select k.name, k.phone, sum(l.amount) due, max(case when l.amount<0 then l.t end) paid, min(case when l.amount>0 then l.t end) first from ledger l join customers k on k.id=l.customer group by k.id having due>0 order by due desc")
    return [("Family", "text"), ("Phone", "text"), ("Owes", "money"), ("Days since they paid", "num")], [[x["name"], x["phone"] or "", x["due"], int((t - (x["paid"] or x["first"])) / 86400)] for x in out]


def r_suppliers(c, a, b):
    return [("Supplier", "text"), ("Phone", "text"), ("You owe", "money")], [list(x.values()) for x in rows(c, "select s.name, s.phone, coalesce(sum(l.amount),0) due from suppliers s left join sledger l on l.supplier=s.id group by s.id order by due desc")]


def r_bought(c, a, b):
    return [("Day", "date"), ("Supplier", "text"), ("Bill", "text"), ("Pay by", "date"), ("Amount", "money")], [list(x.values()) for x in rows(c, "select p.day, s.name, p.no||case p.kind when 'return' then ' (sent back)' else '' end, coalesce(p.due,''), p.total from purchases p join suppliers s on s.id=p.supplier where p.t>=? and p.t<? order by p.t desc", a, b)]


def r_worth(c, a, b):
    """The shop's worth today. What is not in this book, such as shelves or the deposit, is not counted."""
    stock = one(c, "select coalesce(sum(amt(coalesce(b.cost,i.cost),b.qty,case i.loose when 1 then 1000 else 1 end)),0) n from batches b join items i on i.id=b.item where b.qty>0")["n"]
    owed = lambda t, k, sign: one(c, f"select coalesce(sum(n),0) n from (select sum(amount) n from {t} group by {k}) where n*{sign}>0")["n"]  # noqa: E731
    out = [["In the drawer", drawer(c)], ["UPI received", drawer(c, "upi")], ["Card and online money on its way", drawer(c, "card")], ["In the bank", drawer(c, "bank")], ["Cheques you hold", bank.waiting(c, "in")], ["Goods on the shelf, at cost", stock], ["Families owe you", owed("ledger", "customer", 1)], ["You owe families", owed("ledger", "customer", -1)], ["You owe suppliers", -owed("sledger", "supplier", 1)], ["Suppliers owe you", -owed("sledger", "supplier", -1)], ["Cheques you gave, not cleared yet", -bank.waiting(c, "out")], ["Loans still to pay back", -sum(x["left"] for x in bank.loans(c))],
           ["You owe referrers", -(one(c, "select coalesce(sum(commission),0) n from orders where status='delivered'")["n"] - one(c, "select coalesce(sum(amount),0) n from payouts")["n"])]]
    out = [r for n, r in enumerate(out) if r[1] or n < 2]
    return [("", "text"), ("Today", "money")], [*out, ["The shop is worth", sum(r[1] for r in out)]]


TAX = [("Value", "money"), ("CGST", "money"), ("SGST", "money"), ("IGST", "money")]


def r_gst(c, a, b):
    lines = taxed(c, SOLD, a, b)
    out = [[f"Sales at {r['rate']:g}%", r["value"], r["cgst"], r["sgst"], r["igst"]] for r in by_rate(lines)]
    home, buys = store.settings(c)["gstin"][:2], [0, 0, 0, 0]
    for x in rows(c, "select l.cost, l.gst, s.gstin from plines l join purchases p on p.id=l.purchase join suppliers s on s.id=p.supplier where p.t>=? and p.t<? and s.gstin<>''", a, b):
        tax = round(x["cost"] * x["gst"] / (100 + x["gst"]))
        buys = [p + q for p, q in zip(buys, (x["cost"] - tax, *((0, 0, tax) if x["gstin"][:2] != home else (tax - tax // 2, tax // 2, 0))), strict=True)]
    owe = [sum(r[n] for r in out) - buys[n - 1] for n in (2, 3, 4)]
    return [("", "text"), *TAX], [*out, ["Bought from registered suppliers", *buys], ["Tax to pay, before your accountant checks", None, *owe]]


def r_hsn(c, a, b):
    out = {}
    for x in taxed(c, SOLD, a, b):
        r = out.setdefault((x["hsn"] or "none", x["rate"]), [0, 0, 0, 0])
        for n, k in enumerate(("value", "cgst", "sgst", "igst")):
            r[n] += x[k]
    return [("HSN", "text"), ("Rate", "pct"), *TAX], [[*k, *v] for k, v in sorted(out.items())]


def r_b2b(c, a, b):
    out = {}
    irn = {x["ord"]: x["irn"] for x in rows(c, "select ord, irn from papers where irn<>''")}
    for x in taxed(c, SOLD + " and k.gstin<>''", a, b):
        r = out.setdefault((x["no"], x["rate"]), [x["no"], str(datetime.fromtimestamp(x["done"], store.TZ).date()), x["who"], x["gstin"], x["rate"], 0, 0, 0, 0, irn.get(x["ord"], "")])
        for n, k in enumerate(("value", "cgst", "sgst", "igst"), 5):
            r[n] += x[k]
    return [("Bill", "text"), ("Day", "date"), ("Name", "text"), ("GSTIN", "text"), ("Rate", "pct"), *TAX, ("IRN", "text")], list(out.values())


def r_log(c, a, b):
    return [("Day", "date"), ("Time", "text"), ("Who", "text"), ("What", "text"), ("Details", "text")], [[str(x.date()), x.strftime("%H:%M"), m["by"], m["what"], m["body"]] for m in rows(c, "select * from log where t>=? and t<? order by t desc limit 2000", a, b) for x in [datetime.fromtimestamp(m["t"], store.TZ)]]


# name: (title, function, does it cover a period, group, words that ask for it)
REPORTS = {
    "profit": ("Profit", r_profit, 1, "Money", "profit earn labh lav munafa লাভ मुनाफ़ा मुनाफा लाभ kamai"), "days": ("Sales by day", r_days, 1, "Money", "sale sales sold bikri bikkiri বিক্রি बिक्री sell"), "cash": ("Money in and out", r_cash, 1, "Money", "cash drawer taka নগদ नक़द নগদ upi bank money"),
    "spent": ("What you spent", r_spent, 1, "Money", "spent expense expenses kharcha khoroch খরচ खर्च ख़र्च rent"), "worth": ("What you own and owe", r_worth, 0, "Money", "own worth balance"),
    "items": ("Best sellers", r_items, 1, "Goods", "best top item items seller sellers product products most"), "groups": ("Sales by group", r_groups, 1, "Goods", "group groups category categories"), "stock": ("Stock and its value", r_stock, 0, "Goods", "stock shelf maal মাল माल left স্টক"), "sleeping": ("Money asleep", r_sleeping, 0, "Goods", "sleeping dead slow unsold asleep"),
    "serials": ("Serial numbers", rooms.report, 0, "Goods", "serial serials imei warranty"), "rooms": ("Goods in each room", rooms.by_room, 0, "Goods", "room rooms godown gudam গুদাম गोदाम"),
    "losses": ("Lost, broken, expired", r_losses, 1, "Goods", "lost loss losses broken expired missing"), "bought": ("What you bought", r_bought, 1, "Goods", "bought purchase purchases buy কেনা खरीद"),
    "people": ("Best families", r_people, 1, "People", "family families customer customers people khoddher"), "dues": ("Who owes you", r_dues, 0, "People", "owe owes due dues baki udhar udhaar বাকি बाकी उधार बाक़ी khata"), "suppliers": ("Whom you owe", r_suppliers, 0, "People", "supplier suppliers mahajan মহাজন"), "staff": ("Sales by person", r_staff, 1, "People", "staff helper"),
    "hours": ("Busy hours", r_hours, 1, "People", "hour hours busy time"), "bills": ("All bills", r_bills, 1, "Tax and records", "bill bills invoice invoices"),
    "gst": ("GST summary", r_gst, 1, "Tax and records", "gst tax 3b"), "b2b": ("Bills to GST numbers", r_b2b, 1, "Tax and records", "b2b gstr"), "hsn": ("Sales by HSN", r_hsn, 1, "Tax and records", "hsn"), "log": ("Who did what", r_log, 1, "Tax and records", "log who did changed")}


def report(q):
    name = q.get("name") if q.get("name") in REPORTS else "days"
    title, fn, period, _, _ = REPORTS[name]
    try:
        first, last = str(date.fromisoformat(q.get("first") or str(today().replace(day=1)))), str(date.fromisoformat(q.get("last") or str(today())))
    except ValueError as e:
        raise Bad("Pick the days.") from e
    with store.db() as c:
        cols, out = fn(c, moment(first), moment(last, 1))
        find = text(q.get("find"), 60).lower()
        if find:
            out = [r for r in out if any(find in str(v).lower() for v in r)]
        note = {"gst": "Prepared for your accountant. It does not file a return.", "profit": "Only as right as the buying prices you filled in.", "worth": "What is not in this book, such as the shop’s deposit, is not counted."}.get(name, "")
        # a running balance, a price per piece or a percentage makes no sum
        sums = [sum(r[n] or 0 for r in out) if kind in ("money", "num") and head not in ("Left there", "Days since they paid") else None for n, (head, kind) in enumerate(cols)] if name not in ("profit", "worth", "gst") and out and any(kind in ("money", "num") for _, kind in cols) else None
        return {"name": name, "title": title, "cols": cols, "rows": out[:5000], "sums": sums, "first": first if period else None, "last": last, "note": note}


# ---- all of it, to take away

def export():
    """Every table as a sheet, without passwords, sign-ins and the phones' notice addresses."""
    raw = io.BytesIO()
    with store.db(alone=False) as c, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        for t in [x["name"] for x in rows(c, "select name from sqlite_master where type='table' and name not like 'sqlite_%'")]:
            if t in ("sessions", "push", "counters", "written"):
                continue
            hide = {"staff": ("salt", "hash"), "customers": ("token",), "orders": ("token", "key"), "affiliates": ("token",)}.get(t, ())
            out, data = io.StringIO(), rows(c, f"select * from {t}")
            w = csv.writer(out)
            if data:
                w.writerow([k for k in data[0] if k not in hide])
                w.writerows([[safe(v) for k, v in r.items() if k not in hide] for r in data])
            z.writestr(f"{t}.csv", "\ufeff" + out.getvalue())
        z.writestr("READ ME.txt", "Amounts are in paise: 100 is one rupee. Loose goods are counted in grams or ml. Times are seconds since 1970, UTC.\n")
    return raw.getvalue()


def safe(v):
    """A name such as =HYPERLINK(...) must not run when the sheet is opened."""
    return "'" + v if isinstance(v, str) and re.match(r"[=+\-@\t]", v) else v


def note(what, body):
    """One line in the record of who did what. No photos, no passwords."""
    small = {k: v for k, v in body.items() if k not in ("photo", "password", "text", "p256dh", "auth", "endpoint", "key")}
    with store.db() as c:
        c.execute("insert into log values(?,?,?,?)", (now().timestamp(), store.by(), what, json.dumps(small, ensure_ascii=False)[:300]))
