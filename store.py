"""What the shop knows: stock, households, orders, rounds, dues and referrals. One SQLite file, no web code and no AI here.

Money is in paise. A day belongs to the shop's own time zone (SHOP_TZ, default Asia/Kolkata).
"""
import calendar
import csv
import difflib
import functools
import io
import json
import os
import re
import secrets
import sqlite3
import statistics
import threading
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(os.environ.get("DOORSTEP_DATA", Path.home() / ".local/share/doorstep"))
TZ = ZoneInfo(os.environ.get("SHOP_TZ", "Asia/Kolkata"))
LOCK = threading.RLock()
OPEN = "('new','asking','accepted','out')"
STAGES = {0: (90, 60, 30, 0), 1: (3, 1, 0)}          # days before expiry when the shop is told; 1 = fresh goods such as milk
SETTINGS = {"name": "My store", "phone": "", "address": "", "upi": "", "open": 1, "fee": 0, "free_over": 0, "min": 0, "pickup": 1,
            "ref_pct": 3, "ref_orders": 10, "cutoff": 30, "haal": "04-15", "ai_daily": 40, "evening": 21,
            "gst": "none", "gstin": "", "points_pct": 0, "paper": 58, "colour": "red", "hours": "", "place": "", "pin": "", "state": "", "scale": "", "scale_flag": "21"}
MONEY = ("fee", "free_over", "min")
SCHEMA = """
create table if not exists settings(key text primary key, value text);
create table if not exists sessions(hash text primary key, until real);
create table if not exists items(id integer primary key, name text not null, unit text default '', grp text default '', price int not null, aliases text default '[]', fresh int default 0, med int default 0, active int default 1);
create table if not exists batches(id integer primary key autoincrement, item int not null, qty int not null check(qty >= 0), expiry text, price int, told int);
create table if not exists sold(item int, t real, qty int);
create table if not exists customers(id integer primary key, token text unique, phone text unique, name text, address text, lang text default 'en', remind int default 0, credit int default 0, ref int, created real);
create table if not exists orders(id integer primary key autoincrement, token text unique, key text unique, customer int, status text, kind text, pay text, name text, phone text, address text, note text default '', round int, day text, fee int default 0, goods int default 0, affiliate int, commission int default 0, known int default 1, created real, changed real);
create table if not exists lines(id integer primary key autoincrement, ord int, item int, batch int, name text, unit text default '', price int default 0, qty int, was text);
create table if not exists picks(line int, batch int, qty int, expiry text);
create table if not exists ledger(id integer primary key, customer int, t real, amount int, what text, ord int);
create table if not exists affiliates(id integer primary key, token text unique, code text unique, name text, phone text unique, upi text default '', pct real, status text, created real);
create table if not exists payouts(id integer primary key, affiliate int, t real, amount int);
create table if not exists rounds(id integer primary key, area text, time text, days text, places int, host int, active int default 1);
create table if not exists meds(id integer primary key, customer int, name text, expiry text, told int);
create table if not exists sets(id integer primary key, name text, note text default '', first text, last text, items text);
create table if not exists shelves(id integer primary key, name text, file text, spots text default '[]', t real);
create table if not exists nudges(customer int, kind text, t real, primary key(customer, kind));
create table if not exists money(id integer primary key, t real, amount int, way text, what text, who text default '', note text default '', ref int, by text default '');
create table if not exists points(customer int, t real, n int, ord int);
create table if not exists coupons(code text primary key, pct real default 0, off int default 0, min int default 0, first text, last text, most int default 0, active int default 1);
create table if not exists suppliers(id integer primary key, name text unique collate nocase, phone text default '', gstin text default '');
create table if not exists purchases(id integer primary key autoincrement, supplier int, no text default '', day text, due text, total int, kind text default 'bill', t real, by text default '');
create table if not exists plines(purchase int, item int, name text, unit text default '', per int default 1, qty int, cost int, gst real default 0, hsn text default '', expiry text);
create table if not exists written(key text primary key, t real, out text);
create table if not exists sledger(id integer primary key, supplier int, t real, amount int, what text, ref int);
create table if not exists losses(t real, item int, qty int, cost int, why text, by text default '');
create table if not exists series(name text primary key, n int);
create table if not exists staff(id integer primary key, name text unique collate nocase, role text, salt text, hash text, active int default 1);
create table if not exists log(t real, by text, what text, body text);
create table if not exists fridge(customer int, id text, w text, key text, qty int, gone int default 0, t real, primary key(customer, id));
create table if not exists standing(id integer primary key, customer int, item int, qty int, days text, round int, away text, made text);
create table if not exists waits(customer int, item int, t real, told int default 0, primary key(customer, item));
create table if not exists pools(id integer primary key, item int, price int, need int, first text, last text, was int, done real);
create table if not exists rooms(id integer primary key, name text unique collate nocase, active int default 1);
create table if not exists serials(id integer primary key, item int, no text collate nocase, t real, purchase int, line int, ord int, sold real, gone text, unique(item, no));
create table if not exists cheques(id integer primary key, way text, kind text, who int, name text, amount int, no text default '', bank text default '', day text, state text, t real, moved real, by text default '');
create table if not exists loans(id integer primary key, name text, amount int, rate real, emi int, start text, t real, by text default '');
create table if not exists loanpays(id integer primary key, loan int, t real, principal int, interest int);
create table if not exists papers(ord int primary key, irn text default '', ack text default '', ack_day text default '', qr text default '', ewb text default '', ewb_day text default '', trip text default '{}');
create table if not exists parcels(ord int primary key, courier text default '', awb text default '', link text default '', status text default '', cost int default 0, shipment text default '', t real);
create table if not exists paylinks(id text primary key, ord int, amount int, url text, state text, t real);
create table if not exists push(endpoint text primary key, p256dh text, auth text, customer int);
create table if not exists counters(day text, name text, n int, primary key(day, name));
create index if not exists i1 on batches(item); create index if not exists i2 on lines(ord); create index if not exists i3 on orders(customer);
create index if not exists i4 on orders(status); create index if not exists i5 on sold(item, t); create index if not exists i6 on ledger(customer);
create index if not exists i10 on serials(no); create index if not exists i11 on serials(ord); create index if not exists i12 on serials(line);
create index if not exists i7 on picks(line); create index if not exists i8 on money(t);
"""
GROWN = {     # columns that came after the first version, so an older shop.db opens too
    "items": ("mrp int", "cost int default 0", "gst real default 0", "hsn text default ''", "code text default ''", "loose int default 0", "photo text", "about text default ''", "bulk_qty int default 0", "bulk_price int default 0", "counted real default 0", "serial int default 0", "warranty int default 0", "plu int default 0"),
    "batches": ("cost int", "room int"), "sessions": ("staff int",), "customers": ("cap int default 0", "gstin text default ''", "place text default ''", "pin text default ''", "state text default ''"),
    "plines": ("back int",),
    "lines": ("cut int default 0", "per int default 1", "cost int default 0", "gst real default 0", "hsn text default ''"),
    "orders": ("no text", "disc int default 0", "points int default 0", "coupon text", "done real", "by text default ''", "stars int", "said text", "trouble text", "back int", "paid int default 0", "there text")}
WHO = threading.local()               # who is signed in on this request, for the log and the bills


class Bad(Exception):
    """Something the person can put right. The text is shown to them."""


class SoldOut(Bad):
    pass


def amt(price, qty, per=1):
    """Money for a quantity. Loose goods are counted in grams or ml and priced by the kg or litre (per = 1000). Half a paisa goes up."""
    n = (2 * abs(price * qty) + per) // (2 * per)
    return n if price * qty >= 0 else -n


def by():
    return getattr(WHO, "name", "")


def now():
    return datetime.now(TZ)


def today():
    return now().date()


@contextmanager
def db(alone=True):
    """alone=False is for a long report: it only reads, so the counter does not wait for it."""
    if getattr(WHO, "con", None):              # inside another piece of work: one transaction, all or nothing
        yield WHO.con
        return
    with LOCK if alone else nullcontext():
        WHO.con = con = sqlite3.connect(DATA / "shop.db")
        con.row_factory = sqlite3.Row
        con.create_function("amt", 3, amt, deterministic=True)
        try:
            with con:
                yield con
        finally:
            WHO.con = None
            con.close()


def setup():
    (DATA / "photos").mkdir(parents=True, exist_ok=True, mode=0o700)
    con = sqlite3.connect(DATA / "shop.db")
    con.execute("pragma journal_mode=wal")     # a report can read while the counter writes
    con.close()
    with db() as c:
        c.executescript(SCHEMA)
        old = "done" not in {x["name"] for x in rows(c, "pragma table_info(orders)")}
        for table, cols in GROWN.items():
            have = {x["name"] for x in rows(c, f"pragma table_info({table})")}
            for col in cols:
                if col.split()[0] not in have:
                    c.execute(f"alter table {table} add column {col}")
        c.execute("create index if not exists i9 on orders(back)")
        if old:
            c.execute("update orders set done=changed where status='delivered'")
    AFTER.clear()


def rows(c, q, *a):
    return [dict(r) for r in c.execute(q, a)]


def one(c, q, *a):
    r = c.execute(q, a).fetchone()
    return dict(r) if r else None


def need(c, table, i, what):
    r = one(c, f"select * from {table} where id=?", int(i or 0))
    if not r:
        raise Bad(f"That {what} is gone.")
    return r


def settings(c):
    return SETTINGS | {r["key"]: json.loads(r["value"]) for r in rows(c, "select * from settings")}


def count(name, limit):
    """Adds one to today's counter. False when the day's limit is reached."""
    with db() as c:
        c.execute("insert into counters values(?,?,1) on conflict do update set n=n+1", (str(today()), name))
        return one(c, "select n from counters where day=? and name=?", str(today()), name)["n"] <= limit


# ---- reading what people type

DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९", "01234567890123456789")


def text(v, limit, what=None):
    v = re.sub(r"[ \t]+", " ", str(v or "")).strip()[:limit]
    if what and not v:
        raise Bad(f"Fill in {what}.")
    return v


def phone(v):
    d = re.sub(r"\D", "", str(v or "").translate(DIGITS))
    m = re.fullmatch(r"(?:0|91)?([6-9]\d{9})", d)
    if not m:
        raise Bad("Write a mobile number with 10 digits.")
    return m[1]


def decimal(v):
    """A number as people write it. 1e999999 is not one, and would keep the shop busy for minutes."""
    v = str(v).translate(DIGITS).replace(",", "").strip()
    if len(v) > 20 or "e" in v.lower():
        raise ValueError(v)
    return Decimal(v)


def paise(v, what="the price"):
    try:
        n = int((decimal(re.sub(r"[₹\s]|^rs\.?", "", str(v), flags=re.I)) * 100).to_integral_value())
    except (InvalidOperation, ValueError, OverflowError):
        n = -1
    if not 0 <= n <= 1_000_000_000:          # one crore rupees
        raise Bad(f"Write {what} as a number, for example 45 or 45.50.")
    return n


def number(v, what="the quantity", high=100_000):
    try:
        n = int(decimal(v))
    except (InvalidOperation, ValueError, OverflowError):
        n = -1
    if not 0 <= n <= high:
        raise Bad(f"Write {what} as a whole number.")
    return n


def expiry(v):
    """As printed on the pack: 31/05/2027, 05/2027, May 2027 or 2027-05-31. A month means its last day. Empty means it does not expire."""
    v = str(v or "").translate(DIGITS).strip().lower()
    if not v or v in ("-", "none", "na", "n/a"):
        return None
    try:
        if m := re.fullmatch(r"(\d{4})-(\d\d?)-(\d\d?)(?:[ t].*)?", v):
            return str(date(*map(int, m.groups())))
        m = re.fullmatch(r"(?:(\d\d?)[/.\- ]*)?([a-z]{3})[a-z]*[ ./-]*(\d{4}|\d\d)", v) or re.fullmatch(r"(?:(\d\d?)[/.\- ])?(\d\d?)[/.\- ](\d{4}|\d\d)", v)
        if not m:
            raise ValueError(v)
        month, year = int(m[2]) if m[2].isdigit() else [x.lower() for x in calendar.month_abbr].index(m[2]), int(m[3])
        year += 2000 * (year < 100)
        if m[1]:
            return str(date(year, month, int(m[1])))
        return str(date(year, month, calendar.monthrange(year, month)[1]))
    except (ValueError, IndexError) as e:
        raise Bad("Write the expiry date as on the pack: 31/05/2027 or 05/2027.") from e


def days_left(day):
    return (date.fromisoformat(day) - today()).days


# ---- stock

GOOD = "qty > 0 and (expiry is null or expiry >= ?)"


def in_stock(v, item, what="the quantity"):
    """What the shop types, in pieces, or in kg or litres for loose goods -> what is stored."""
    if not item["loose"]:
        return number(v, what)
    try:
        n = int(decimal(v) * 1000)
    except (InvalidOperation, ValueError, OverflowError):
        n = -1
    if not 0 <= n <= 100_000_000:
        raise Bad(f"Write {what} in {item['unit']}, for example 2.5.")
    return n


def much(n, item):
    """12, or 750 g, or 2.5 kg."""
    if not item["loose"]:
        return str(n)
    small = "ml" if item["unit"] == "l" else "g"
    return f"{n / 1000:g} {item['unit']}" if n >= 1000 else f"{n} {small}"


def rate(i, qty):
    """The price of one: lower from a certain number on, when the shop offers that."""
    return i["bulk_price"] if i["bulk_qty"] and qty >= i["bulk_qty"] else i["price"]


def on_shelf(c, item, batch=None):
    if batch:
        return (one(c, f"select qty from batches where id=? and item=? and price is not null and {GOOD}", batch, item, str(today())) or {"qty": 0})["qty"]
    return one(c, f"select coalesce(sum(qty),0) n from batches where item=? and price is null and {GOOD}", item, str(today()))["n"]


def take(c, line, short=False):
    """Takes a line from the shelf, first the batch that expires first. short: it has left the shop already, so take what the book has and mark the item to be counted."""
    left, day, item = line["qty"], str(today()), one(c, "select cost, loose, unit from items where id=?", line["item"])
    per, cost = 1000 if item["loose"] else 1, 0
    where, a = ("id=? and price is not null", line["batch"]) if line["batch"] else ("item=? and price is null", line["item"])
    for b in rows(c, f"select * from batches where {where} and {GOOD} order by room is not null, expiry is null, expiry, id", a, day):
        n = min(left, b["qty"])
        c.execute("update batches set qty=qty-? where id=?", (n, b["id"]))
        c.execute("insert into picks values(?,?,?,?)", (line["id"], b["id"], n, b["expiry"]))
        cost += amt(item["cost"] if b["cost"] is None else b["cost"], n, per)
        left -= n
        if not left:
            break
    if left and not short:
        raise SoldOut(f"Only {much(line['qty'] - left, item)} of {line['name']} left. Lower the number, or offer something else.")
    if left:
        cost += amt(item["cost"], left, per)
        c.execute("update items set counted=0 where id=?", (line["item"],))
    c.execute("update lines set cost=? where id=?", (cost, line["id"]))
    c.execute("insert into sold values(?,?,?)", (line["item"], now().timestamp(), line["qty"]))


def put_back(c, order):
    for x in rows(c, "select item, qty from lines where ord=? and item is not null and id in (select line from picks)", order):
        c.execute("insert into sold values(?,?,?)", (x["item"], now().timestamp(), -x["qty"]))
    for p in rows(c, "select p.*, l.item from picks p join lines l on l.id=p.line where l.ord=?", order):
        if not c.execute("update batches set qty=qty+? where id=?", (p["qty"], p["batch"])).rowcount:
            c.execute("insert into batches(item,qty,expiry) values(?,?,?)", (p["item"], p["qty"], p["expiry"]))
    c.execute("delete from picks where line in (select id from lines where ord=?)", (order,))
    c.execute("update serials set line=null, ord=null, sold=null where ord=?", (order,))


def room(c, v):
    """None is the shop itself."""
    return need(c, "rooms", v, "room")["id"] if v else None


def catalogue(c):
    """What a customer can buy. A discounted batch is its own entry, with its date shown."""
    day, out = str(today()), []
    stock = {r["item"]: r["n"] for r in rows(c, f"select item, sum(qty) n from batches where price is null and {GOOD} group by item", day)}
    soon = rows(c, f"select * from batches where price is not null and {GOOD} order by expiry", day)
    for i in rows(c, "select * from items where active=1 order by grp, name"):
        per = 1000 if i["loose"] else 1
        base = {"item": i["id"], "name": i["name"], "unit": i["unit"], "grp": i["grp"], "aliases": json.loads(i["aliases"]), "per": per, "step": 1 if per == 1 else 50 if i["price"] >= 50_000 else 250,
                **{k: i[k] for k in ("photo", "about", "mrp") if i[k]}}
        more = {"bulk_qty": i["bulk_qty"], "bulk_price": i["bulk_price"]} if i["bulk_qty"] else {}
        out.append({"key": str(i["id"]), "price": i["price"], "left": min(stock.get(i["id"], 0), 50 * per), **base, **more})
        out += [{"key": f"{i['id']}b{b['id']}", "price": b["price"], "full": i["price"], "left": min(b["qty"], 50 * per), "expiry": b["expiry"], **base} for b in soon if b["item"] == i["id"]]
    return out


RATES = (0, 0.25, 1.5, 3, 5, 18, 40)


def save_item(b):
    name, price, loose = text(b.get("name"), 80, "the name"), paise(b.get("price")), int(bool(b.get("loose")))
    aliases = json.dumps([a for a in (text(x, 60) for x in str(b.get("aliases", "")).split(",")) if a][:30], ensure_ascii=False)
    some = lambda k, what: paise(b[k], what) if str(b.get(k) or "").strip() else 0  # noqa: E731
    unit, mrp, gst = text(b.get("unit"), 30), some("mrp", "the MRP") or None, float(b.get("gst") or 0)
    if loose:
        unit = "l" if unit.lower() in ("l", "lt", "litre", "liter") else "kg"
    if mrp and price > mrp:
        raise Bad("The price is above the MRP on the pack. That is not allowed.")
    if gst not in RATES:
        raise Bad("GST is one of " + ", ".join(f"{x:g}" for x in RATES) + " percent.")
    vals = {"name": name, "unit": unit, "grp": text(b.get("grp"), 40), "price": price, "aliases": aliases, "fresh": int(bool(b.get("fresh"))), "med": int(bool(b.get("med"))), "active": int(b.get("active", True) is not False), "loose": loose,
            "mrp": mrp, "gst": gst, "hsn": re.sub(r"\D", "", str(b.get("hsn") or ""))[:8], "code": re.sub(r"\W", "", str(b.get("code") or ""))[:32], "about": text(b.get("about"), 300), "bulk_price": some("bulk_price", "the lower price")}
    vals |= {"serial": int(bool(b.get("serial"))), "warranty": number(b.get("warranty") or 0, "the warranty in months", 240), "plu": number(b.get("plu") or 0, "the number on the scale", 99_999)}
    if loose and vals["serial"]:
        raise Bad("Loose goods have no serial numbers.")
    if vals["plu"] and not loose:
        raise Bad("A number on the scale is for loose goods.")
    vals["bulk_qty"] = in_stock(b["bulk_qty"], vals) if str(b.get("bulk_qty") or "").strip() else 0
    if bool(vals["bulk_qty"]) != bool(vals["bulk_price"]) or vals["bulk_price"] >= price > 0:
        raise Bad("For a lower price on more, fill in both: from how many, and a price below the normal one.")
    if str(b.get("cost") or "").strip():
        vals["cost"] = paise(b["cost"], "what you pay for it")
    with db() as c:
        same = one(c, "select id from items where name=? collate nocase and unit=? collate nocase and loose=? and id<>?", name, unit, loose, int(b.get("id") or 0))
        if same:
            raise Bad(f"{name} {unit} is already in the shop.")
        if vals["code"] and (twin := one(c, "select name from items where code=? and id<>?", vals["code"], int(b.get("id") or 0))):
            raise Bad(f"That barcode belongs to {twin['name']}.")
        if vals["plu"] and (twin := one(c, "select name from items where plu=? and id<>?", vals["plu"], int(b.get("id") or 0))):
            raise Bad(f"That number on the scale belongs to {twin['name']}.")
        if b.get("id"):
            old = need(c, "items", b["id"], "item")
            if old["loose"] != loose and one(c, "select 1 from batches where item=? and qty>0", old["id"]):
                raise Bad("Set the stock to 0 first. Pieces and kilos cannot be mixed.")
            c.execute(f"update items set {','.join(k + '=?' for k in vals)} where id=?", (*vals.values(), old["id"]))
            return {"id": old["id"]}
        i = c.execute(f"insert into items({','.join(vals)}) values({','.join('?' * len(vals))})", tuple(vals.values())).lastrowid
        if str(b.get("qty") or "").strip():
            c.execute("insert into batches(item,qty,expiry) values(?,?,?)", (i, in_stock(b["qty"], vals), expiry(b.get("expiry"))))
        return {"id": i}


def lose(c, item, qty, cost, why):
    """Goods that left without being sold. A negative number was found again."""
    i = one(c, "select cost, loose from items where id=?", item)
    c.execute("insert into losses values(?,?,?,?,?,?)", (now().timestamp(), item, qty, amt(i["cost"] if cost is None else cost, qty, 1000 if i["loose"] else 1), why, by()))


def save_batch(b):
    """New stock, a corrected count, or a lower price for stock that expires soon."""
    with db() as c:
        old = need(c, "batches", b["id"], "batch") if b.get("id") else None
        i = need(c, "items", old["item"] if old else b.get("item"), "item")
        qty, day = in_stock(b.get("qty"), i), expiry(b.get("expiry"))
        price = paise(b["price"]) if str(b.get("price") or "").strip() else None
        if old:
            if b.get("had") is not None:       # what the form showed: goods sold since then stay sold
                qty = max(0, old["qty"] + qty - in_stock(b["had"], i))
            told = old["told"] if old["expiry"] == day else None
            c.execute("update batches set qty=?, expiry=?, price=?, told=? where id=?", (qty, day, price, told, old["id"]))
            if qty != old["qty"]:
                lose(c, i["id"], old["qty"] - qty, old["cost"], "expired" if old["expiry"] and days_left(old["expiry"]) < 0 else "count")
        else:
            c.execute("insert into batches(item,qty,expiry,price,room) values(?,?,?,?,?)", (i["id"], qty, day, price, room(c, b.get("room"))))
    return {}


def to_count(c, n=5):
    """A few items to count each day: the ones the book was wrong about first, then those not counted for the longest, dear ones first."""
    t = now().timestamp()
    return rows(c, f"""select i.id, i.name, i.unit, i.loose, coalesce(sum(b.qty),0) have, i.counted from items i left join batches b on b.item=i.id and b.qty>0 and b.room is null where i.active=1 and i.counted<? group by i.id
        having have>0 or (i.counted=0 and exists(select 1 from sold s where s.item=i.id)) order by cast((?-i.counted)/604800 as int) desc, i.price*have desc limit {int(n)}""", t - 6 * 86400, t)


def save_count(b):
    """What is really in the shop, or in one store room. The difference is written down as lost or found."""
    with db() as c:
        i = need(c, "items", b["item"], "item")
        where = room(c, b.get("room"))
        real, bs = in_stock(b.get("qty"), i), rows(c, "select * from batches where item=? and qty>0 and room is ? order by expiry is null, expiry, id", i["id"], where)
        gap = sum(x["qty"] for x in bs) - real
        left = gap
        for x in bs if gap > 0 else ():
            n = min(left, x["qty"])
            c.execute("update batches set qty=qty-? where id=?", (n, x["id"]))
            left -= n
        if gap < 0 and bs:
            c.execute("update batches set qty=qty+? where id=?", (-gap, bs[-1]["id"]))
        elif gap < 0:
            c.execute("insert into batches(item,qty,room) values(?,?,?)", (i["id"], -gap, where))
        if gap:
            lose(c, i["id"], gap, None, "count")
        if not where:
            c.execute("update items set counted=? where id=?", (now().timestamp(), i["id"]))
        return {"gap": gap, "said": much(abs(gap), i)}


def item_photo(b, jpeg):
    with db() as c:
        i = need(c, "items", b["id"], "item")
        if i["photo"]:
            (DATA / "photos" / i["photo"]).unlink(missing_ok=True)
        c.execute("update items set photo=? where id=?", (keep_photo(jpeg) if jpeg else None, i["id"]))
    return {}


def keep_photo(jpeg):
    file = secrets.token_hex(12) + ".jpg"
    (DATA / "photos" / file).write_bytes(jpeg)
    return file


HEADS = {"name": r"^(item|product|medicine|goods)?\s*(name|description|particulars?)$|^(item|product|particulars?)$", "price": r"^(m\.?r\.?p\.?|price|rate|sale.*(price|rate)|selling.*|retail.*)( ?\(.*\))?$",
         "qty": r"^(qty|quantity|stock|(closing|current|available|in).*(stock|qty|quantity)|balance)$", "expiry": r"^exp.*$", "grp": r"^(group|category|dept|department|type)$",
         "unit": r"^(unit|pack|packing|size|pack size)$"}


def read_sheet(raw):
    raw = str(raw).lstrip("\ufeff").strip("\r\n")
    table = [r for r in csv.reader(io.StringIO(raw), delimiter="\t" if "\t" in raw.split("\n")[0] else ",") if any(x.strip() for x in r)]
    if not table:
        raise Bad("Paste the rows from your sheet first.")
    if len(table) > 20_000:
        raise Bad("That sheet has more than 20,000 rows. Split it in parts.")
    heads = {}
    for n, cell in enumerate(table[0]):
        for k, pattern in HEADS.items():
            if k not in heads and re.fullmatch(pattern, cell.strip().lower()):
                heads[k] = n
                break
    if "name" in heads:
        if not {"price", "qty"} <= heads.keys():
            raise Bad("The first row needs headings for name, price and quantity.")
        table, start = table[1:], 2
    else:
        start = 1
        heads = dict(zip(("name", "price", "qty", "expiry", "grp", "unit"), range(6), strict=True))
    out, wrong = [], []
    for n, r in enumerate(table, start):
        cell = {k: (r[i].strip() if i < len(r) else "") for k, i in heads.items()}
        try:
            out.append({"name": text(cell["name"], 80, "the name"), "price": paise(cell["price"]), "qty": number(cell["qty"] or 0), "expiry": expiry(cell.get("expiry")),
                        "grp": text(cell.get("grp"), 40), "unit": text(cell.get("unit"), 30)})
        except Bad as e:
            wrong.append(f"Row {n}: {e}")
    if wrong:
        raise Bad("\n".join(wrong[:8] + ([f"and {len(wrong) - 8} more rows"] if len(wrong) > 8 else [])))
    return out


def import_sheet(b):
    """mode 'count': the sheet is the full count of these items and replaces theirs. mode 'add': the sheet is a delivery that just came in."""
    sheet, counted, look = read_sheet(b.get("text", "")), b.get("mode") == "count", bool(b.get("look"))
    with db() as c:
        have = {(i["name"].lower(), i["unit"].lower()): i for i in rows(c, "select * from items")}
        groups, new = {}, 0
        for r in sheet:
            groups.setdefault((r["name"].lower(), r["unit"].lower()), []).append(r)
        for k, rs in groups.items():
            i, r = have.get(k), rs[-1]
            new += not i
            if look:
                continue
            if i:
                c.execute("update items set price=?, grp=case when ?='' then grp else ? end where id=?", (r["price"], r["grp"], r["grp"], i["id"]))
                iid = i["id"]
            else:
                iid = c.execute("insert into items(name,unit,grp,price,med) values(?,?,?,?,?)", (r["name"], r["unit"], r["grp"], r["price"], int("medic" in r["grp"].lower()))).lastrowid
            kept, per = {}, 1000 if i and i["loose"] else 1
            if counted:
                old = rows(c, "select * from batches where item=? and room is null", iid)       # goods in the store rooms stay
                kept = {x["expiry"]: x for x in old}
                gone = sum(x["qty"] for x in old) - sum(x["qty"] for x in rs) * per
                if gone > 0:         # what left the shelf since the last count was sold at the counter
                    c.execute("insert into sold values(?,?,?)", (iid, now().timestamp(), gone))
                c.execute("delete from batches where item=? and room is null", (iid,))
            for x in rs:
                was = kept.get(x["expiry"], {})
                c.execute("insert into batches(item,qty,expiry,price,told,cost) values(?,?,?,?,?,?)", (iid, x["qty"] * per, x["expiry"], was.get("price"), was.get("told"), was.get("cost")))
        missing = sum(k not in groups for k in have) if counted else 0
        return {"new": new, "known": len(groups) - new, "pieces": sum(r["qty"] for r in sheet), "missing": missing}


def expiring(c, within=90):
    out = rows(c, "select b.*, i.name, i.unit, i.loose, i.price as full, i.fresh from batches b join items i on i.id=b.item where b.qty>0 and b.expiry is not null and b.expiry<=? order by b.expiry", str(today() + timedelta(within)))
    for b in out:
        b["days"] = days_left(b["expiry"])
    return [b for b in out if not b["fresh"] or b["days"] <= STAGES[1][0]]


def newly_expiring(c, table="batches"):
    """Rows that passed one more warning line since they were last told. Marks them as told."""
    out = []
    source = expiring(c) if table == "batches" else rows(c, "select m.*, 0 fresh from meds m join customers k on k.id=m.customer where k.remind=1")
    for b in source:
        stage = min((s for s in STAGES[b["fresh"]] if days_left(b["expiry"]) <= s), default=None)
        if stage is not None and (b["told"] is None or stage < b["told"]):
            c.execute(f"update {table} set told=? where id=?", (stage, b["id"]))
            out.append(b)
    return out


def reorder(c):
    """Items that run out within a week at the pace of the last 28 days."""
    t, out = now().timestamp(), []
    for s in rows(c, "select item, sum(qty) n, min(t) first from sold where t>? group by item having n>0", t - 28 * 86400):
        i = one(c, "select id, name, unit, loose, cost, (select p.supplier from plines l join purchases p on p.id=l.purchase where l.item=items.id order by p.id desc limit 1) supplier from items where id=? and active=1", s["item"])
        if not i:
            continue
        rate, left = s["n"] / max(7, (t - s["first"]) / 86400), on_shelf(c, s["item"])
        if left < rate * 7:
            out.append({**i, "left": left, "days": int(left / rate), "buy": max(1, round(rate * 21 - left))})
    return sorted(out, key=lambda x: x["days"])


# ---- reading a list without AI

UNITS = r"(?:kgs?|kilos?|g|gms?|grams?|l|lt|ltrs?|litres?|liters?|ml|pcs?|pieces?|packets?|pkts?|packs?|bottles?|dozen|কেজি|কিলো|গ্রাম|লিটার|প্যাকেট|টা|টি|পিস|किलो|ग्राम|लीटर|पैकेट)"


@functools.lru_cache(50_000)
def words(s):
    return re.findall(r"[^\W_]+(?:[\u0980-\u09ff\u0900-\u097f\w]*)", re.sub(r"[^\w\s\u0980-\u09ff\u0900-\u097f]", " ", s.translate(DIGITS).lower()))


@functools.lru_cache(200_000)
def alike(a, b):
    if a == b:
        return 1
    if 2 * min(len(a), len(b)) < .8 * (len(a) + len(b)):
        return 0
    if sum(x in b for x in a) < .4 * (len(a) + len(b)):      # cannot reach the .8 that callers ask for; much cheaper than the real count
        return 0
    return difflib.SequenceMatcher(None, a, b).ratio()


def size(s):
    """'5 kg' -> 5000 g, '500ml' -> 500 ml."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kgs?|kilos?|কেজি|কিলো|किलो|g|gms?|grams?|গ্রাম|ग्राम|l|lt|ltrs?|lit(?:re|er)s?|লিটার|लीटर|ml)(?![a-z])", s.translate(DIGITS).lower())
    if not m:
        return None
    small = m[2] in ("g", "gm", "gms", "gram", "grams", "গ্রাম", "ग्राम", "ml")
    return round(float(m[1]) * (1 if small else 1000)), "v" if m[2][0] == "l" or m[2] in ("ml", "লিটার", "लीटर") else "w"


def match_line(line, items):
    """One written line -> (catalogue entry or None, how many). Sure matches only: a wrong guess costs more than a question."""
    want = size(line)
    bare = re.sub(rf"\d+(?:\.\d+)?\s*{UNITS}?(?![^\W\d_])", " ", line.translate(DIGITS).lower())
    asked = [w for w in words(bare) if not re.fullmatch(UNITS + r"|x|of|the|and", w)]
    if not asked:
        return None, 1
    best = []
    for i in items:
        if i.get("expiry") or not i["left"]:
            continue
        for title in [i["name"], *i["aliases"]]:
            have = words(title)
            hit = [max((alike(w, h) for h in have), default=0) for w in asked]
            if hit and min(hit) >= .8:
                best.append((sum(hit) / len(hit) + .5 * len(asked) / max(len(have), len(asked)), i))
                break
    if not best:
        return None, 1
    plain = re.search(rf"(?:^|\bx\s*)(\d{{1,2}})(?!\d|\.|\s*(?:kg|kilo|g|gm|gram|l|lt|ltr|lit|ml|কেজি|কিলো|গ্রাম|লিটার|किलो|ग्राम|लीटर))|(?<![\d.])(\d{{1,2}})\s*(?:pcs?|pieces?|packets?|pkts?|packs?|bottles?|টা|টি|পিস|প্যাকেট|पैकेट)?\s*$", line.translate(DIGITS).lower().strip())
    n = max(1, int(next((g for g in plain.groups() if g), 1))) if plain else 1
    top = max(s for s, _ in best)
    close = [i for s, i in best if s >= top - .08]
    if want:
        by_weight = next((i for i in close if i.get("per", 1) > 1 and want[1] == ("v" if i["unit"] == "l" else "w")), None)

        def packs(i):
            if i.get("per", 1) > 1:
                return 0
            have = size(i["unit"]) or size(i["name"])
            return want[0] // have[0] if have and have[1] == want[1] and have[0] <= want[0] and want[0] % have[0] == 0 else 0
        fits = sorted((i for i in close if packs(i)), key=packs)
        if fits and (packs(fits[0]) == 1 or not by_weight):
            return fits[0], min(packs(fits[0]) if packs(fits[0]) > 1 else n, fits[0]["left"])      # "2 atta 5 kg" is two bags
        return (by_weight, min(want[0], by_weight["left"])) if by_weight else (None, 1)
    if len(close) > 1:
        return None, 1
    return close[0], min(n if close[0].get("per", 1) == 1 else 4 * close[0]["step"], close[0]["left"])


def match_read(written, names, amount, items):
    """A line the AI has read -> as match_line. The words as written come first: they may be ones the shop has taught. Names that point to two items are a question."""
    i, n = match_line(written, items)
    if i:
        return i, n
    got = {i["key"]: (i, n) for i, n in (match_line(f"{x} {amount}", items) for x in names[:4]) if i}
    return got.popitem()[1] if len(got) == 1 else (None, 1)


def learn(c, item, said):
    """The shop said what a written line means. Next time the list knows it."""
    said = " ".join(w for w in words(re.sub(rf"\d+(?:\.\d+)?\s*{UNITS}?(?![^\W\d_])", " ", said.translate(DIGITS).lower())))
    i = one(c, "select name, aliases from items where id=?", item)
    names = json.loads(i["aliases"])
    if 2 < len(said) <= 60 and said not in names and said != i["name"].lower():
        c.execute("update items set aliases=? where id=?", (json.dumps((names + [said])[-30:], ensure_ascii=False), item))


# ---- rounds

def upcoming(c, ahead=3):
    out, t, cut = [], now(), timedelta(minutes=settings(c)["cutoff"])
    for d in range(ahead):
        day = t.date() + timedelta(d)
        for r in rows(c, "select * from rounds where active=1 order by time"):
            leaves = datetime.combine(day, datetime.strptime(r["time"], "%H:%M").time(), TZ)
            if str(day.weekday()) not in r["days"] or t > leaves - cut:
                continue
            used = one(c, "select count(*) n from orders where round=? and day=? and status not in ('cancelled','rejected')", r["id"], str(day))["n"]
            out.append({"id": r["id"], "day": str(day), "in": d, "area": r["area"], "time": r["time"], "left": max(0, r["places"] - used), "closes": (leaves - cut).timestamp()})
    return out


# ---- orders

def shop_front(c, me=None):
    s, day = settings(c), str(today())
    k = one(c, "select * from customers where token=?", me) if me else None
    sets = [{**x, "items": json.loads(x["items"])} for x in rows(c, "select * from sets where (first is null or first<=?) and (last is null or last>=?) order by last is null, last", day, day)]
    shelves = [{**x, "spots": json.loads(x["spots"])} for x in rows(c, "select id, name, file, spots from shelves order by id")]
    return {"shop": {**{x: s[x] for x in ("name", "phone", "address", "open", "fee", "free_over", "min", "pickup", "ref_pct", "ref_orders", "points_pct", "colour", "hours")}, **stars(c)}, "items": catalogue(c), "pools": pools(c), "with": goes_with(c), "rounds": upcoming(c),
            "sets": sets, "shelves": shelves, "me": household(c, k) if k else None}


def stars(c):
    x = one(c, "select count(*) n, avg(stars) avg from orders where stars is not null and changed>?", now().timestamp() - 365 * 86400)
    return {"stars": round(x["avg"], 1), "rated": x["n"]} if x["n"] >= 5 else {}


def goes_with(c):
    """What families buy together, from the last half year: item -> up to three others."""
    if AFTER.get("with_until", 0) < now().timestamp():
        near = {}
        for x in rows(c, """select a.item a, b.item b, count(*) n from lines a join lines b on b.ord=a.ord and b.item<>a.item join orders o on o.id=a.ord where o.status='delivered' and o.kind<>'return' and o.done>?
                group by a.item, b.item having n>=3 order by n desc""", now().timestamp() - 180 * 86400):
            if len(near.setdefault(x["a"], [])) < 3:
                near[x["a"]].append(x["b"])
        AFTER.update({"with": near, "with_until": now().timestamp() + 6 * 3600})
    return AFTER["with"]


# ---- para price: the more the neighbourhood buys, the lower the price

def pool_count(c, p):
    """An order counts once the shop has accepted it, so nobody can reach the target with orders that are not real."""
    a, b = (datetime.combine(date.fromisoformat(d), datetime.min.time(), TZ).timestamp() for d in (p["first"], p["last"]))
    return one(c, "select coalesce(sum(l.qty),0) n from lines l join orders o on o.id=l.ord where l.item=? and o.created>=? and o.created<? and o.status in ('accepted','out','delivered')", p["item"], a, b + 86400)["n"]


def pools(c, everything=False):
    day = str(today())
    return [{**p, "have": pool_count(c, p)} for p in rows(c, "select p.*, i.name, i.unit, i.loose from pools p join items i on i.id=p.item where i.active=1 and (? or (p.first<=? and p.last>=?)) order by p.last desc limit 50", int(everything), day, day)]


def save_pool(b):
    with db() as c:
        if b.get("remove"):
            end_pool(c, need(c, "pools", b["id"], "offer"))
            c.execute("delete from pools where id=?", (int(b["id"]),))
            return {}
        i = need(c, "items", b.get("item"), "item")
        price, wanted, last = paise(b.get("price"), "the lower price"), in_stock(b.get("need"), i, "how many"), expiry(b.get("last"))
        if not 0 < price < i["price"]:
            raise Bad("The para price must be lower than the normal price.")
        if not wanted or not last or days_left(last) < 0:
            raise Bad("Fill in how many must be bought, and until which day.")
        if one(c, "select 1 from pools where item=? and last>=?", i["id"], str(today())):
            raise Bad("There is already a para price for this item.")
        c.execute("insert into pools(item,price,need,first,last,was) values(?,?,?,?,?,?)", (i["id"], price, wanted, str(today()), last, i["price"]))
    return {}


def end_pool(c, p):
    if p["done"]:
        c.execute("update items set price=? where id=? and price=?", (p["was"], p["item"], p["price"]))


def settle_pools():
    """When enough is bought, everybody gets the lower price: open orders are lowered, families who paid already get the difference in their khata. Returns whom to tell."""
    told = []
    with db() as c:
        for p in rows(c, "select p.*, i.name from pools p join items i on i.id=p.item where p.last>=? and p.done is null", str(today())):
            if pool_count(c, p) < p["need"]:
                continue
            c.execute("update pools set done=? where id=?", (now().timestamp(), p["id"]))
            c.execute("update items set price=? where id=?", (p["price"], p["item"]))
            start = datetime.combine(date.fromisoformat(p["first"]), datetime.min.time(), TZ).timestamp()
            for x in rows(c, "select l.*, o.status, o.customer, (select coalesce(sum(r.qty),0) from lines r join orders b on b.id=r.ord where b.back=l.ord and r.was=cast(l.id as text)) back from lines l join orders o on o.id=l.ord where l.item=? and l.batch is null and l.price>? and o.created>=? and o.status not in ('cancelled','rejected','estimate') and o.kind<>'return'", p["item"], p["price"], start):
                if x["status"] == "delivered":
                    if x["customer"] and x["qty"] + x["back"]:
                        c.execute("insert into ledger(customer,t,amount,what,ord) values(?,?,?,'para',?)", (x["customer"], now().timestamp(), amt(p["price"] - x["price"], x["qty"] + x["back"], x["per"]), x["ord"]))
                        c.execute("update lines set cut=? where id=?", (x["price"] - p["price"], x["id"]))      # goods that come back later are paid back at the lower price
                else:
                    c.execute("update lines set price=? where id=?", (p["price"], x["id"]))
                    total(c, x["ord"])
                if x["customer"]:
                    told.append((x["customer"], p["name"], p["price"]))
        for p in rows(c, "select * from pools where last<? and done is not null and was is not null", str(today())):
            end_pool(c, p)
            c.execute("update pools set was=null where id=?", (p["id"],))
    return list(dict.fromkeys(told))


# ---- coupons and points

def coupon_off(c, code, goods):
    k = one(c, "select * from coupons where code=?", code)
    return 0 if not k or goods < k["min"] else min(goods, k["off"] or round(goods * k["pct"] / 100))


def coupon(c, code, phone_no=None):
    """The coupon, None when there is no such code, or Bad when it is over."""
    k, day = one(c, "select * from coupons where code=? and active=1", code), str(today())
    if not k:
        return None
    used = "select count(*) n from orders where coupon=? and status not in ('cancelled','rejected')"
    if (k["first"] and day < k["first"]) or (k["last"] and day > k["last"]) or (k["most"] and one(c, used, code)["n"] >= k["most"]):
        raise Bad(f"The code {code} is over.")
    if phone_no and one(c, used + " and phone=?", code, phone_no)["n"]:
        raise Bad(f"You have used the code {code} already.")
    return k


def save_coupon(b):
    code = re.sub(r"[^A-Z0-9]", "", str(b.get("code") or "").upper())[:20]
    with db() as c:
        if b.get("remove"):
            c.execute("update coupons set active=0 where code=?", (code,))
            return {}
        if len(code) < 3:
            raise Bad("Give the code 3 letters or more.")
        if one(c, "select 1 from affiliates where code=?", code):
            raise Bad("A referrer has that code. Pick another one.")
        pct, off = float(Decimal(str(b.get("pct") or 0))), paise(b.get("off") or 0, "the amount")
        if not 0 <= pct <= 90 or bool(pct) == bool(off):
            raise Bad("Give either a percentage up to 90, or an amount.")
        c.execute("insert or replace into coupons values(?,?,?,?,?,?,?,1)", (code, pct, off, paise(b.get("min") or 0, "the smallest order"), expiry(b.get("first")), expiry(b.get("last")), number(b.get("most") or 0)))
    return {}


def check_code(b):
    """For the customer, before the order is sent."""
    code = text(b.get("code"), 20).upper()
    with db() as c:
        if coupon(c, code):
            goods = max(0, int(b.get("goods") or 0))
            k = one(c, "select min from coupons where code=?", code)
            if goods < k["min"]:
                raise Bad(f"The code {code} works from ₹{k['min'] / 100:g}.")
            return {"off": coupon_off(c, code, goods)}
        if one(c, "select 1 from affiliates where code=? and status='active'", code):
            return {"off": 0}
    raise Bad(f"We don't know the code {code}. Check it, or leave it out.")


def points_of(c, customer):
    return max(0, one(c, "select coalesce(sum(n),0) n from points where customer=?", customer)["n"])


def earn_points(c, customer, spent, oid):
    n = int(spent * settings(c)["points_pct"] / 100)
    if customer and n > 0:
        c.execute("insert into points values(?,?,?,?)", (customer, now().timestamp(), n, oid))


def balance(c, customer):
    return one(c, "select coalesce(sum(amount),0) n from ledger where customer=?", customer)["n"]


def household(c, k):
    """A family's own page: what they may see about themselves. An order from a phone we do not know stays off it: a stranger may hold this page."""
    past = rows(c, "select id, token, status, kind, goods, fee, disc, goods+fee-disc due, created from orders where customer=? and known=1 and kind<>'estimate' order by id desc limit 30", k["id"])
    for o in past:
        o["lines"] = rows(c, "select item, name, unit, qty, per from lines where ord=?", o["id"])
    # only after a delivery: until then nobody has shown that this phone number is theirs
    aff = one(c, "select token from affiliates where phone=? and exists(select 1 from orders where customer=? and known=1 and status='delivered')", k["phone"], k["id"])
    return {"name": k["name"], "phone": k["phone"], "address": k["address"], "lang": k["lang"], "remind": k["remind"], "credit": k["credit"], "due": balance(c, k["id"]), "orders": past,
            "ledger": rows(c, "select t, amount, what from ledger where customer=? order by id desc limit 30", k["id"]), "meds": [{**m, "days": days_left(m["expiry"])} for m in rows(c, "select id, name, expiry from meds where customer=? order by expiry", k["id"])],
            "usual": [r["item"] for r in habits(c, k["id"]) if r["days"] <= 7], "points": points_of(c, k["id"]), "waits": [w["item"] for w in rows(c, "select item from waits where customer=?", k["id"])],
            "standing": rows(c, "select s.id, s.item, s.qty, s.days, s.round, s.away, i.name, i.unit, i.loose, i.price from standing s join items i on i.id=s.item where s.customer=? order by s.id", k["id"]), "affiliate": aff and aff["token"]}


def total(c, oid):
    s, o = settings(c), one(c, "select kind, points, coupon from orders where id=?", oid)
    goods = one(c, "select coalesce(sum(amt(price,qty,per)),0) n from lines where ord=?", oid)["n"]
    fee = 0 if o["kind"] != "home" or (s["free_over"] and goods >= s["free_over"]) else s["fee"]
    off = coupon_off(c, o["coupon"], goods) if o["coupon"] else 0
    use = min(o["points"], goods - off)
    if use < o["points"]:                      # only what is needed is spent, also when the order gets smaller
        c.execute("update orders set points=? where id=?", (use, oid))
        c.execute("update points set n=? where ord=? and n<0", (-use, oid))
    disc = off + use
    c.execute("update orders set goods=?, fee=?, disc=?, changed=? where id=?", (goods, fee, disc, now().timestamp(), oid))
    return goods + fee - disc


def find_household(c, who, name, address, lang, me, by_shop):
    """The family with this number. Only their own phone or the shop may change what is kept about them."""
    k = one(c, "select * from customers where phone=?", who)
    if k:
        if by_shop or secrets.compare_digest(str(me or "").encode(), k["token"].encode()):
            c.execute("update customers set name=?, address=case when ?='' then address else ? end where id=?", (name, address, address, k["id"]))
        return k, False
    token = secrets.token_urlsafe(18)
    i = c.execute("insert into customers(token,phone,name,address,lang,created) values(?,?,?,?,?,?)", (token, who, name, address, lang if lang in ("en", "bn", "hi") else "en", now().timestamp())).lastrowid
    return one(c, "select * from customers where id=?", i), True


def place(b, by_shop=False, standing=None):
    """An order from the customer's phone, one the shop types in after a call, or a standing order of the family given."""
    key = text(b.get("key"), 64) or secrets.token_urlsafe(12)
    kind = "home" if b.get("kind") == "home" else "pickup"
    with db() as c:
        s = settings(c)
        done = one(c, "select o.token, o.known, k.token me from orders o join customers k on k.id=o.customer where o.key=?", key)
        if done:                      # the same tap sent twice over a bad line
            return {"token": done["token"], "me": done["me"] if done["known"] else None}
        if not by_shop and not s["open"]:
            raise Bad("The shop is not taking orders right now.")
        if kind == "pickup" and not s["pickup"] and not by_shop:
            raise Bad("This shop delivers only.")
        who, name = standing["phone"] or "" if standing else phone(b.get("phone")), text(b.get("name"), 60, "your name")
        address = text(b.get("address"), 300, "the address" if kind == "home" else None)
        if not standing and one(c, f"select count(*) n from orders where phone=? and status in {OPEN}", who)["n"] >= 4:
            raise Bad("There are already 4 open orders for this number. Call the shop to change one.")
        if not by_shop and one(c, "select count(*) n from orders where status='new'")["n"] >= 100:   # shortcut: one ceiling against floods; add a check per sender if it is ever reached
            raise Bad("The shop has more orders than it can handle right now. Please call.")
        lines, shown = [], 0
        for x in list(b.get("items") or [])[:150]:
            m = re.fullmatch(r"(\d+)(?:b(\d+))?", str(x.get("key")))
            i = m and one(c, "select * from items where id=? and active=1", int(m[1]))
            if not i:
                raise Bad("Something on your list is no longer sold. Reload the page.")
            per = 1000 if i["loose"] else 1
            qty, batch = number(x.get("qty"), high=99 * per), int(m[2]) if m[2] else None
            if not qty:
                continue
            left = on_shelf(c, i["id"], batch)
            if left < qty and not standing:
                raise Bad(f"Only {much(left, i)} of {i['name']} left." if left else f"{i['name']} is sold out.")
            price = one(c, "select price from batches where id=?", batch)["price"] if batch else rate(i, qty)
            lines.append((i["id"], batch, i["name"], i["unit"], price, qty, per, i["gst"], i["hsn"]))
            shown += amt(price, qty, per)
        notes = [n for n in (text(x, 120) for x in list(b.get("notes") or [])[:40]) if n]
        if not lines and not notes:
            raise Bad("Your list is empty.")
        if not by_shop and b.get("goods") is not None and int(b["goods"]) != shown:
            raise Bad("A price has changed. Look at your list again.")
        if shown < s["min"] and kind == "home" and not notes and not by_shop:
            raise Bad(f"Home delivery starts at ₹{s['min'] // 100}.")
        aff, code = None, text(b.get("code"), 20).upper()
        cut = coupon(c, code, who) if code else None
        if cut and shown < cut["min"]:
            raise Bad(f"The code {code} works from ₹{cut['min'] / 100:g}.")
        if code and not cut:
            aff = one(c, "select * from affiliates where code=? and status='active'", code)
            if not aff:
                raise Bad(f"We don't know the code {code}. Check it, or leave it out.")
        rnd, day = None, None
        if kind == "home" and b.get("round"):
            slot = next((r for r in upcoming(c) if r["id"] == int(b["round"]) and r["day"] == b.get("day")), None)
            if not slot or not slot["left"]:
                raise Bad("That round is full or has closed. Pick another one.")
            rnd, day = slot["id"], slot["day"]
        elif kind == "home" and not by_shop and upcoming(c):
            raise Bad("Pick a delivery round.")
        k, fresh = (standing, False) if standing else find_household(c, who, name, address, b.get("lang"), b.get("me"), by_shop)
        known = fresh or by_shop or secrets.compare_digest(str(b.get("me") or "").encode(), k["token"].encode())
        pay = b.get("pay") if b.get("pay") in ("cash", "upi", "card", "khata") else "cash"
        if pay == "khata" and not (known and k["credit"]):
            raise Bad("The shop has not opened a khata for this number.")
        if fresh and aff and aff["phone"] != who:
            c.execute("update customers set ref=? where id=?", (aff["id"], k["id"]))
        if fresh and b.get("remind") and not by_shop:
            c.execute("update customers set remind=1 where id=?", (k["id"],))
        spend = min(points_of(c, k["id"]), shown) if b.get("points") and known else 0
        token = secrets.token_urlsafe(18)
        oid = c.execute("insert into orders(token,key,customer,status,kind,pay,name,phone,address,note,round,day,known,created,coupon,points,by) values(?,?,?,'new',?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (token, key, k["id"], kind, pay, name, who, address, text(b.get("note"), 300), rnd, day, int(known), now().timestamp(), cut and code, spend, by() if by_shop else "")).lastrowid
        if spend:
            c.execute("insert into points values(?,?,?,?)", (k["id"], now().timestamp(), -spend, oid))
        c.executemany(f"insert into lines(ord,item,batch,name,unit,price,qty,per,gst,hsn) values({oid},?,?,?,?,?,?,?,?,?)", lines)
        c.executemany(f"insert into lines(ord,name,qty) values({oid},?,1)", [(n,) for n in notes])
        due = total(c, oid)
        return {"token": token, "id": oid, "total": due, "me": k["token"] if known else None}


def accept(c, o):
    for x in rows(c, "select * from lines where ord=?", o["id"]):
        if x["item"] is None:
            raise Bad(f"First say what “{x['name']}” is, or take it off.")
        take(c, x)
    c.execute("update lines set was=null where ord=?", (o["id"],))
    move(c, o, "accepted")


def move(c, o, status):
    if status == "cancelled" and one(c, "select 1 from papers where ord=? and irn||ewb<>''", o["id"]):
        raise Bad("This bill has an e-invoice or an e-way bill. Cancel it on the government’s portal first, then take its numbers out under Tax papers.")
    c.execute("update orders set status=?, changed=? where id=?", (status, now().timestamp(), o["id"]))


def edit_lines(c, o, lines):
    """The shop lowers a number, swaps an item, or says what a written line means. Anything but less of the same must be agreed by the customer."""
    ask, mine = False, {x["id"]: x for x in rows(c, "select * from lines where ord=?", o["id"])}
    for x in lines:
        old, qty = mine.get(int(x["id"])), number(x.get("qty"), high=99_000)
        if not old:
            raise Bad("That order has changed. Reload the page.")
        if not qty:
            c.execute("delete from lines where id=?", (old["id"],))
            continue
        if x.get("item") and int(x["item"]) != old["item"]:
            i = need(c, "items", x["item"], "item")
            c.execute("update lines set item=?, batch=null, name=?, unit=?, price=?, qty=?, was=?, per=?, gst=?, hsn=? where id=?", (i["id"], i["name"], i["unit"], rate(i, qty), qty, old["was"] or old["name"], 1000 if i["loose"] else 1, i["gst"], i["hsn"], old["id"]))
            if old["item"] is None:
                learn(c, i["id"], old["name"])
            ask = True
        elif qty > old["qty"] and not old["was"]:
            raise Bad("Only the customer can ask for more.")
        else:
            c.execute("update lines set qty=? where id=?", (qty, old["id"]))
    if not one(c, "select id from lines where ord=?", o["id"]):
        raise Bad("Nothing is left on this order. Decline it instead.")
    total(c, o["id"])
    return ask or any(x["was"] for x in rows(c, "select was from lines where ord=?", o["id"]))


NEXT = {"accept": ("new",), "agreed": ("asking",), "out": ("accepted",), "delivered": ("accepted", "out"), "reject": ("new", "asking"), "cancel": ("accepted", "out", "asking")}


def change_order(b):
    do = b["do"]
    with db() as c:
        o = need(c, "orders", b["id"], "order")
        if o["status"] not in NEXT[do]:
            raise Bad("This order has moved on already. Reload the page.")
        if do == "accept":
            if edit_lines(c, o, b.get("lines") or []) and not b.get("agreed"):
                for x in rows(c, "select * from lines where ord=?", o["id"]):
                    if x["item"] is None:
                        raise Bad(f"First say what “{x['name']}” is, or take it off.")
                move(c, o, "asking")
            else:
                accept(c, o)
        elif do == "agreed":          # the customer said yes on the phone
            accept(c, o)
        elif do == "out":
            move(c, o, "out")
        elif do == "delivered":
            deliver(c, o, b.get("pay"))
        else:
            put_back(c, o["id"])
            undo_points(c, o["id"])
            move(c, o, "rejected" if do == "reject" else "cancelled")
        o = one(c, "select * from orders where id=?", o["id"])
        return {"status": o["status"], "customer": o["customer"], "token": o["token"], "order": o["id"]}


def undo_points(c, oid):
    c.execute("delete from points where ord=?", (oid,))


def next_no(c, kind=""):
    """Bill numbers run without gaps within a financial year, as GST asks."""
    y = today().year - (today().month < 4)
    name = f"{kind}{y % 100}-{(y + 1) % 100:02d}"
    c.execute("insert into series values(?,1) on conflict do update set n=n+1", (name,))
    return f"{name}/{one(c, 'select n from series where name=?', name)['n']}"


def cash_book(c, amount, way, what, who="", note="", ref=None):
    """Every rupee that comes in (+) or goes out (-) is one line here."""
    if amount:
        c.execute("insert into money(t,amount,way,what,who,note,ref,by) values(?,?,?,?,?,?,?,?)", (now().timestamp(), amount, way, what, who, note, ref, by()))


def lend(c, k, amount, oid):
    """Goods on credit: only for a family the shop has opened a khata for, and only up to its limit."""
    if not k["credit"]:
        raise Bad(f"The shop has not opened a khata for {k['name']}.")
    owed = balance(c, k["id"])
    if k["cap"] and owed + amount > k["cap"]:
        raise Bad(f"{k['name']} owes ₹{owed / 100:g}. This goes over the limit of ₹{k['cap'] / 100:g}.")
    c.execute("insert into ledger(customer,t,amount,what,ord) values(?,?,?,'order',?)", (k["id"], now().timestamp(), amount, oid))


def supplied_to(k, kind):
    """The state that decides between CGST/SGST and IGST. Kept on the bill, so a family that moves does not change old tax."""
    return (k["gstin"] or "")[:2] or (k["state"] if kind == "home" else "") if k else ""


def deliver(c, o, pay=None):
    due = o["goods"] + o["fee"] - o["disc"]
    t, k = now().timestamp(), one(c, "select * from customers where id=?", o["customer"])
    pay = pay if pay in ("cash", "upi", "card", "khata") else o["pay"]
    paid = min(o["paid"], due)         # what they paid online stands in their khata; more than the bill stays there
    if paid:
        c.execute("insert into ledger(customer,t,amount,what,ord) values(?,?,?,'prepaid',?)", (k["id"], t, paid, o["id"]))
    if paid and paid == due:
        pay = "card"
    elif pay == "khata":
        lend(c, k, due - paid, o["id"])
    else:
        cash_book(c, due - paid, pay, "sale", k["name"], ref=o["id"])
    s, host = settings(c), one(c, "select host from rounds where id=?", o["round"] or 0)
    ref = k["ref"] if one(c, "select count(*) n from orders where customer=? and affiliate=? and status='delivered' and kind<>'return'", k["id"], k["ref"] or 0)["n"] < s["ref_orders"] else None
    a = one(c, "select * from affiliates where id=? and status='active' and phone<>?", ref or (host and host["host"]) or 0, k["phone"])
    c.execute("update orders set pay=?, affiliate=?, commission=?, no=?, done=?, there=coalesce(there,?) where id=?", (pay, a and a["id"], round((o["goods"] - o["disc"]) * a["pct"] / 100) if a else 0, o["no"] or next_no(c), o["done"] or t, supplied_to(k, o["kind"]), o["id"]))      # a bill that travelled with the goods keeps its number and day
    earn_points(c, k["id"], o["goods"] - o["disc"], o["id"])
    for m in rows(c, "select l.name, min(p.expiry) expiry from lines l join items i on i.id=l.item join picks p on p.line=l.id join orders o on o.id=l.ord where l.ord=? and o.known=1 and i.med=1 and p.expiry is not null group by l.id", o["id"]):
        c.execute("insert into meds(customer,name,expiry) values(?,?,?)", (k["id"], m["name"], m["expiry"]))
    move(c, o, "delivered")


def customer_order(token):
    with db() as c:
        o = one(c, "select * from orders where token=?", str(token))
        if not o:
            raise Bad("We can't find that order.")
        s, r = settings(c), one(c, "select area, time from rounds where id=?", o["round"] or 0)
        return {**{x: o[x] for x in ("id", "status", "kind", "pay", "day", "goods", "fee", "disc", "created", "changed", "done", "note", "no", "stars", "trouble", "paid")}, "due": o["goods"] + o["fee"] - o["disc"], "round": r,
                "parcel": one(c, "select courier, awb, link, status from parcels where ord=? and awb<>''", o["id"]),
                "lines": rows(c, "select id, name, unit, price, qty, per, gst, hsn, was, item from lines where ord=?", o["id"]), "shop": {x: s[x] for x in ("name", "phone", "upi", "address", "gst", "gstin")}}


def customer_answer(b):
    """Yes to the shop's changes, the order without them, or no order at all."""
    try:
        return answer(b)
    except SoldOut as e:              # sold in the meantime: back to the shop, which looks at it again
        with db() as c:
            c.execute("update orders set status='new' where token=? and status='asking'", (str(b["token"]),))
        raise Bad("One of these has just been sold. The shop will look at your list again.") from e


def answer(b):
    with db() as c:
        o = one(c, "select * from orders where token=?", str(b.get("token")))
        if not o or o["status"] not in (("new", "asking") if b["do"] == "cancel" else ("asking",)):
            raise Bad("The shop is already working on this order. Call them to change it.")
        if b["do"] == "cancel":
            undo_points(c, o["id"])
            move(c, o, "cancelled")
        else:
            if b["do"] == "without":
                c.execute("delete from lines where ord=? and was is not null", (o["id"],))
                if not one(c, "select id from lines where ord=?", o["id"]):
                    undo_points(c, o["id"])
                    move(c, o, "cancelled")
                    return {"id": o["id"], "status": "cancelled"}
                total(c, o["id"])
            accept(c, o)
        return {"id": o["id"], "status": one(c, "select status from orders where id=?", o["id"])["status"]}


# ---- households

def habits(c, customer):
    """What this family buys again and again, and in how many days it is due."""
    seen, out = {}, []
    for r in rows(c, "select l.item, o.created from lines l join orders o on o.id=l.ord where o.customer=? and o.status='delivered' and o.kind<>'return' and l.item is not null order by o.created", customer):
        seen.setdefault(r["item"], []).append(r["created"])
    for item, ts in seen.items():
        gaps = [(b - a) / 86400 for a, b in zip(ts, ts[1:], strict=False) if b - a > 86400]
        if len(gaps) >= 2:
            i = one(c, "select name from items where id=? and active=1", item)
            every = statistics.median(gaps)
            if i:
                out.append({"item": item, "name": i["name"], "every": round(every), "days": round(every - (now().timestamp() - ts[-1]) / 86400)})
    return sorted(out, key=lambda x: x["days"])


def look_after(c):
    """The people to write to today, most useful reason first, one reason each. Reminders go only to families who asked for them."""
    s, t, out = settings(c), now().timestamp(), []
    snooze = {(n["customer"], n["kind"]): n["t"] for n in rows(c, "select * from nudges")}
    month, day = map(int, s["haal"].split("-"))
    haal = date(today().year, month, day)
    haal_near = 0 <= (haal - today()).days <= 14
    for k in rows(c, "select * from customers"):
        orders = [o["created"] for o in rows(c, "select created from orders where customer=? and status='delivered' and kind<>'return' order by created", k["id"])]
        due, why = balance(c, k["id"]), []
        oldest = one(c, "select min(t) t from ledger where customer=? and amount>0 and t>coalesce((select max(t) from ledger where customer=? and amount<0),0)", k["id"], k["id"])["t"]
        if not k["phone"]:
            continue
        for w in rows(c, "select i.id, i.name from waits w join items i on i.id=w.item where w.customer=?", k["id"]):
            if on_shelf(c, w["id"]):
                why.append(("back", {"what": w["name"]}))
                break
        if k["remind"]:
            med = [m for m in rows(c, "select * from meds where customer=? order by expiry", k["id"]) if days_left(m["expiry"]) <= 30]
            low = [h["name"] for h in habits(c, k["id"]) if -2 * h["every"] < h["days"] <= 2]
            gaps = [(b - a) / 86400 for a, b in zip(orders, orders[1:], strict=False)]
            quiet = (t - orders[-1]) / 86400 if orders else 0
            if med:
                why.append(("med", {"what": med[0]["name"], "days": days_left(med[0]["expiry"])}))
            if haal_near:
                why.append(("haal", {"due": due, "day": str(haal)}))
            if low:
                why.append(("low", {"what": ", ".join(low[:3])}))
            if len(orders) >= 2 and quiet > max(21, 2 * statistics.median(gaps)):
                why.append(("quiet", {"days": int(quiet)}))
            if len(orders) == 1 and quiet < 4:
                why.append(("first", {}))
        if due > 0 and oldest and t - oldest > 30 * 86400:
            why.append(("due", {"due": due, "days": int((t - oldest) / 86400)}))
        why = [(kind, d) for kind, d in why if t - snooze.get((k["id"], kind), 0) > (20 if kind in ("haal", "med", "due") else 7) * 86400]
        if why:
            out.append({"customer": k["id"], "name": k["name"], "phone": k["phone"], "token": k["token"], "lang": k["lang"], "kind": why[0][0], **why[0][1]})
    order = ("med", "back", "haal", "low", "due", "quiet", "first")
    return sorted(out, key=lambda x: order.index(x["kind"]))


def forget(c, k):
    """Takes a family out of the book. The bills stay, without a name, because the shop must keep them."""
    if balance(c, k["id"]):
        raise Bad("Their khata is still open. Settle it first.")
    if one(c, "select 1 from cheques where kind='customer' and who=? and state in ('hand','bank')", k["id"]):
        raise Bad("A cheque of theirs is still open.")
    if one(c, f"select 1 from orders where customer=? and status in {OPEN}", k["id"]):
        raise Bad("They still have an open order.")
    for table in ("meds", "push", "fridge", "standing", "waits", "points", "nudges"):
        c.execute(f"delete from {table} where customer=?", (k["id"],))
    c.execute("update orders set name='', phone='', address='', note='', said=null, trouble=null where customer=?", (k["id"],))
    c.execute("update money set who='' where what in ('sale','khata') and who=?", (k["name"],))
    c.execute("update cheques set name='Removed' where kind='customer' and who=?", (k["id"],))
    c.execute("update customers set name='Removed', phone=null, address='', gstin='', place='', pin='', state='', remind=0, credit=0, token=? where id=?", (secrets.token_urlsafe(18), k["id"]))


def add_person(b):
    """A family the shop knows already, perhaps with an old due from the paper khata. The number can come later."""
    with db() as c:
        who, name = phone(b["phone"]) if str(b.get("phone") or "").strip() else None, text(b.get("name"), 60, "the name")
        if who and one(c, "select 1 from customers where phone=?", who):
            raise Bad("There is already a family with this number.")
        i = c.execute("insert into customers(token,phone,name,address,credit,created) values(?,?,?,?,1,?)", (secrets.token_urlsafe(18), who, name, text(b.get("address"), 300), now().timestamp())).lastrowid
        if str(b.get("due") or "").strip():
            c.execute("insert into ledger(customer,t,amount,what) values(?,?,?,'due')", (i, now().timestamp(), paise(b["due"], "the due")))
        return {"id": i}


def person(i):
    with db() as c:
        k = need(c, "customers", i, "household")
        ref = one(c, "select name from affiliates where id=?", k["ref"] or 0)
        return {**household(c, k), "id": k["id"], "token": k["token"], "habits": habits(c, k["id"]), "cap": k["cap"], "gstin": k["gstin"], "place": k["place"], "pin": k["pin"], "state": k["state"], "stranger": bool(one(c, "select 1 from orders where customer=? and known=0", k["id"])), "ref": ref and ref["name"]}


def save_me(b):
    with db() as c:
        k = one(c, "select * from customers where token=?", str(b.get("me")))
        if not k:
            raise Bad("Ask the shop for the link to your page.")
        do = b["do"]
        if do == "med":
            day = expiry(b.get("expiry"))
            if not day:
                raise Bad("Write the expiry date as on the pack: 31/05/2027 or 05/2027.")
            if one(c, "select count(*) n from meds where customer=?", k["id"])["n"] >= 100:
                raise Bad("That is a lot of medicines. Remove old ones first.")
            c.execute("insert into meds(customer,name,expiry) values(?,?,?)", (k["id"], text(b.get("name"), 80, "the name"), day))
        elif do == "unmed":
            c.execute("delete from meds where id=? and customer=?", (int(b["id"]), k["id"]))
        elif do == "remind":
            c.execute("update customers set remind=? where id=?", (int(bool(b.get("on"))), k["id"]))
            if not b.get("on"):
                c.execute("delete from push where customer=?", (k["id"],))
        elif do == "lang" and b.get("lang") in ("en", "bn", "hi"):
            c.execute("update customers set lang=? where id=?", (b["lang"], k["id"]))
        return household(c, one(c, "select * from customers where id=?", k["id"]))


def save_person(b):
    with db() as c:
        AFTER.clear()
        k = need(c, "customers", b["id"], "household")
        if b["do"] == "credit":
            c.execute("update customers set credit=? where id=?", (int(bool(b.get("on"))), k["id"]))
        elif b["do"] == "paid":
            n = paise(b.get("amount"), "the amount")
            c.execute("insert into ledger(customer,t,amount,what) values(?,?,?,'paid')", (k["id"], now().timestamp(), -n))
            cash_book(c, n, b.get("way") if b.get("way") in ("upi", "card", "bank") else "cash", "khata", k["name"], ref=k["id"])
        elif b["do"] == "refund":     # they paid too much, or an order they had paid was cancelled
            n, ahead = paise(b.get("amount"), "the amount"), -balance(c, k["id"])
            if not 0 < n <= ahead:
                raise Bad(f"They are ₹{max(0, ahead) / 100:g} ahead. Give back that or less.")
            c.execute("insert into ledger(customer,t,amount,what) values(?,?,?,'refund')", (k["id"], now().timestamp(), n))
            cash_book(c, -n, b.get("way") if b.get("way") in ("upi", "card", "bank") else "cash", "khata", k["name"], "given back", k["id"])
        elif b["do"] == "due":
            c.execute("insert into ledger(customer,t,amount,what) values(?,?,?,'due')", (k["id"], now().timestamp(), paise(b.get("amount"), "the amount")))
        elif b["do"] == "newlink":    # a lost phone: the old link stops working
            c.execute("update customers set token=? where id=?", (secrets.token_urlsafe(18), k["id"]))
            c.execute("update orders set known=1 where customer=?", (k["id"],))
            c.execute("delete from push where customer=?", (k["id"],))
        elif b["do"] == "details":
            who = phone(b["phone"]) if str(b.get("phone") or "").strip() else None
            if who and one(c, "select 1 from customers where phone=? and id<>?", who, k["id"]):
                raise Bad("Another family has this number.")
            c.execute("update customers set name=?, phone=?, address=?, cap=?, gstin=?, place=?, pin=?, state=? where id=?", (text(b.get("name"), 60, "the name"), who, text(b.get("address"), 300), paise(b.get("cap") or 0, "the limit"), gstin(b.get("gstin")), text(b.get("place"), 30), pin(b.get("pin")), state(b.get("state")), k["id"]))
        elif b["do"] == "forget":
            forget(c, k)
        elif b["do"] == "nudged":
            if b.get("kind") == "back":
                c.execute("delete from waits where customer=?", (k["id"],))
            c.execute("insert or replace into nudges values(?,?,?)", (k["id"], text(b["kind"], 10), now().timestamp()))
    return {}


# ---- referrals: one level only, paid on delivered orders of families who are new to the shop

def gstin(v):
    v = re.sub(r"\s", "", str(v or "")).upper()
    if v and not re.fullmatch(r"\d\d[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]", v):
        raise Bad("A GSTIN has 15 letters and digits, for example 19ABCDE1234F1Z5.")
    return v


STATES = {"01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
          "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
          "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands",
          "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh"}


def pin(v):
    v = re.sub(r"\s", "", str(v or "").translate(DIGITS))
    if v and not re.fullmatch(r"[1-9]\d{5}", v):
        raise Bad("A PIN code has 6 digits.")
    return v


def state(v):
    if v and v not in STATES:
        raise Bad("Pick the state from the list.")
    return v or ""


def new_code(c, name):
    base = re.sub(r"[^A-Z]", "", name.upper().split()[0])[:8] or "SHOP"
    for n in range(100):
        code = base if not n and len(base) > 2 else f"{base}{secrets.randbelow(900) + 100}"
        if not one(c, "select id from affiliates where code=?", code) and not one(c, "select 1 from coupons where code=?", code):
            return code
    raise Bad("Pick another name.")


def join(b, by_shop=False):
    who, name = phone(b.get("phone")), text(b.get("name"), 60, "your name")
    with db() as c:
        if one(c, "select id from affiliates where phone=?", who):
            raise Bad("This number already has a code. Ask the shop for the link." if not by_shop else "This number already has a code.")
        if not by_shop and one(c, "select count(*) n from affiliates where status='waiting'")["n"] >= 50:
            raise Bad("Many people are waiting for a code. Please call the shop.")
        token = secrets.token_urlsafe(18)
        c.execute("insert into affiliates(token,code,name,phone,upi,pct,status,created) values(?,?,?,?,?,?,?,?)",
                  (token, new_code(c, name), name, who, text(b.get("upi"), 60), settings(c)["ref_pct"], "active" if by_shop else "waiting", now().timestamp()))
        return {"token": token, "name": name}


SUMS = """select a.*, (select count(*) from customers k where k.ref=a.id) people, (select count(*) from orders o where o.affiliate=a.id and o.status='delivered' and o.kind<>'return') orders,
 (select coalesce(sum(commission),0) from orders o where o.affiliate=a.id and o.status='delivered') earned, (select coalesce(sum(amount),0) from payouts p where p.affiliate=a.id) paid from affiliates a"""


def affiliate_page(token):
    with db() as c:
        a = one(c, SUMS + " where token=?", str(token))
        if not a:
            raise Bad("We can't find that page. Ask the shop for your link.")
        s = settings(c)
        return {**{x: a[x] for x in ("name", "code", "pct", "status", "people", "orders", "earned", "paid", "upi")}, "ref_orders": s["ref_orders"], "shop": s["name"], "phone": s["phone"],
                "payouts": rows(c, "select t, amount from payouts where affiliate=? order by id desc limit 20", a["id"])}


def save_affiliate(b):
    if b["do"] == "add":
        return join(b, True)
    with db() as c:
        a = one(c, SUMS + " where a.id=?", int(b["id"]))
        if not a:
            raise Bad("That person is gone.")
        if b["do"] == "status":
            c.execute("update affiliates set status=? where id=?", ("active" if b.get("on") else "stopped", a["id"]))
        elif b["do"] == "pct":
            pct = float(Decimal(str(b.get("pct"))))
            if not 0 <= pct <= 30:
                raise Bad("Commission is between 0 and 30 percent.")
            c.execute("update affiliates set pct=? where id=?", (pct, a["id"]))
        elif b["do"] == "pay":
            amount = paise(b.get("amount"), "the amount")
            if not 0 < amount <= a["earned"] - a["paid"]:
                raise Bad(f"You owe {a['name']} ₹{(a['earned'] - a['paid']) / 100:g}. Pay that or less.")
            c.execute("insert into payouts(affiliate,t,amount) values(?,?,?)", (a["id"], now().timestamp(), amount))
            cash_book(c, -amount, b.get("way") if b.get("way") in ("cash", "card", "bank") else "upi", "referral", a["name"], ref=a["id"])
    return {}


# ---- the shop's own settings and pages

def save_settings(b):
    out = {}
    for k, v in b.items():
        if k not in SETTINGS:
            continue
        if k in MONEY:
            out[k] = paise(v or 0, "the amount")
        elif k in ("ref_pct", "points_pct"):
            out[k] = float(Decimal(str(v or 0)))
            if not 0 <= out[k] <= 30:
                raise Bad(f"{'Commission is' if k == 'ref_pct' else 'Points are'} between 0 and 30 percent.")
        elif k == "gstin":
            out[k] = gstin(v)
        elif k in ("pin", "state"):
            out[k] = {"pin": pin, "state": state}[k](v)
        elif k in ("gst", "colour", "scale", "scale_flag"):
            if v not in {"gst": ("none", "regular", "composition"), "colour": ("red", "green", "blue", "plum", "ink"), "scale": ("", "weight", "price"), "scale_flag": [str(n) for n in range(21, 30)]}[k]:
                raise Bad("Pick one from the list.")
            out[k] = v
        elif k == "haal":
            try:
                out[k] = datetime.strptime(f"2027-{v}", "%Y-%m-%d").strftime("%m-%d")
            except ValueError as e:
                raise Bad("Write the Haal Khata date as month-day, for example 04-15.") from e
        elif k == "phone":
            out[k] = phone(v) if v else ""
        elif isinstance(SETTINGS[k], int):
            out[k] = number(v, "that number", 23 if k == "evening" else 5000)
        else:
            out[k] = text(v, 200, "the shop name" if k == "name" else None)
    with db() as c:
        after = settings(c) | out
        if after["gst"] != "none" and not after["gstin"]:
            raise Bad("Fill in your GSTIN first.")
        c.executemany("insert or replace into settings values(?,?)", [(k, json.dumps(v)) for k, v in out.items()])
    return {}


def save_round(b):
    with db() as c:
        if b.get("remove"):
            c.execute("update rounds set active=0 where id=?", (int(b["id"]),))
            return {}
        try:
            at = datetime.strptime(str(b.get("time")), "%H:%M").strftime("%H:%M")
        except ValueError as e:
            raise Bad("Pick the time the round leaves.") from e
        days = "".join(d for d in "0123456" if d in str(b.get("days", "")))
        if not days:
            raise Bad("Pick at least one day.")
        host = need(c, "affiliates", b["host"], "person")["id"] if b.get("host") else None
        vals = (text(b.get("area"), 60, "the area"), at, days, max(1, number(b.get("places"), "the places", 500)), host)
        if b.get("id"):
            c.execute("update rounds set area=?,time=?,days=?,places=?,host=? where id=?", (*vals, int(b["id"])))
        else:
            c.execute("insert into rounds(area,time,days,places,host) values(?,?,?,?,?)", vals)
    return {}


def save_set(b):
    with db() as c:
        if b.get("remove"):
            c.execute("delete from sets where id=?", (int(b["id"]),))
            return {}
        items = {str(int(k)): number(v, high=99_000) for k, v in dict(b.get("items") or {}).items()}
        items = {k: v for k, v in items.items() if v and need(c, "items", k, "item")}
        if not items:
            raise Bad("Put at least one item on the list.")
        c.execute("insert or replace into sets(id,name,note,first,last,items) values(?,?,?,?,?,?)", (int(b["id"]) if b.get("id") else None, text(b.get("name"), 60, "the name"), text(b.get("note"), 160), expiry(b.get("first")), expiry(b.get("last")), json.dumps(items)))
    return {}


def save_shelf(b, jpeg=None):
    with db() as c:
        if jpeg:
            file = keep_photo(jpeg)
            return {"id": c.execute("insert into shelves(name,file,t) values(?,?,?)", (text(b.get("name"), 60) or "Shelf", file, now().timestamp())).lastrowid, "file": file}
        s = need(c, "shelves", b["id"], "photo")
        if b.get("remove"):
            c.execute("delete from shelves where id=?", (s["id"],))
            (DATA / "photos" / s["file"]).unlink(missing_ok=True)
        else:
            c.execute("update shelves set spots=? where id=?", (json.dumps(clean_spots(c, b.get("spots"))), s["id"]))
    return {}


def clean_spots(c, spots):
    known, out = {r["id"] for r in rows(c, "select id from items")}, []
    for s in list(spots or [])[:80]:
        x, y, w, h = (min(1.0, max(0.0, float(s[k]))) for k in "xywh")
        if int(s["item"]) in known and w > .005 and h > .005:
            out.append({"item": int(s["item"]), "x": round(x, 4), "y": round(y, 4), "w": round(min(w, 1 - x), 4), "h": round(min(h, 1 - y), 4)})
    return out


def day_sums(c):
    start = datetime.combine(today(), datetime.min.time(), TZ).timestamp()
    r = one(c, "select coalesce(sum(kind<>'return'),0) n, coalesce(sum(goods+fee-disc),0) money from orders where status='delivered' and done between ? and ?", start, start + 86400)
    r["new"] = one(c, "select count(*) n from customers where created between ? and ?", start, start + 86400)["n"]
    return r


AFTER = {}                            # reading every family's habits takes a second with a year of orders, and the shop's page asks every 10 seconds


def back_office(role="owner"):
    """All the shop's page needs. The counter does not see costs, a rider sees only what is to be delivered."""
    out = everything()
    if role == "owner":
        return out
    if role == "rider":
        keep = ("day", "rounds", "allrounds")
        return {**{k: ([] if isinstance(v, list) else {}) for k, v in out.items()}, **{k: out[k] for k in keep}, "today": {"n": 0, "money": 0, "new": 0}, "settings": {k: out["settings"][k] for k in ("name", "phone", "colour", "open", "upi")}, "orders": [o for o in out["orders"] if o["status"] in ("accepted", "out")]}
    return without({**out, "affiliates": [], "coupons": [], "staff": [], "suppliers": [], "cheques": [], "today": {"n": 0, "money": 0, "new": 0}}, "cost")


def without(x, key):
    """The same data with one key left out, however deep."""
    if isinstance(x, dict):
        return {k: without(v, key) for k, v in x.items() if k != key}
    return [without(v, key) for v in x] if isinstance(x, list) else x


def everything():
    with db() as c:
        if AFTER.get("until", 0) < now().timestamp():
            AFTER.update(people=look_after(c), until=now().timestamp() + 300)
        orders = rows(c, f"select *, goods+fee-disc due from orders where kind in ('home','pickup') and (status in {OPEN} or trouble is not null or changed>?) order by id desc", now().timestamp() - 3 * 86400)
        for o in orders:
            o["lines"] = rows(c, "select * from lines where ord=?", o["id"])
            o["parcel"] = one(c, "select courier, awb, link, status from parcels where ord=? and awb<>''", o["id"])
            o["first"] = one(c, "select count(*) n from orders where customer=?", o["customer"])["n"] == 1
        items = [{**i, "aliases": json.loads(i["aliases"]), "batches": []} for i in rows(c, "select * from items order by active desc, name")]
        by = {i["id"]: i for i in items}
        for b in rows(c, "select id, item, qty, expiry, price, cost, room from batches where qty>0 order by expiry is null, expiry"):
            by[b["item"]]["batches"].append(b)
        people = rows(c, "select k.id, k.name, k.phone, k.address, k.credit, k.remind, k.cap, (select coalesce(sum(n),0) from points p where p.customer=k.id) points, (select coalesce(sum(amount),0) from ledger l where l.customer=k.id) due, (select count(*) from orders o where o.customer=k.id and o.status='delivered' and o.kind<>'return') orders, (select max(created) from orders o where o.customer=k.id) last from customers k where k.name<>'Removed' or k.phone is not null order by last desc")
        return {"settings": settings(c), "orders": orders, "items": items, "expiring": expiring(c), "reorder": reorder(c), "people": people, "today": day_sums(c), "after": AFTER["people"],
                "affiliates": rows(c, SUMS + " order by a.status='waiting' desc, a.name"), "rounds": rows(c, "select * from rounds where active=1 order by time"), "allrounds": rows(c, "select id, area, time from rounds"),
                "sets": [{**x, "items": json.loads(x["items"])} for x in rows(c, "select * from sets")], "shelves": [{**x, "spots": json.loads(x["spots"])} for x in rows(c, "select * from shelves")], "day": str(today()),
                "suppliers": rows(c, "select s.*, (select coalesce(sum(amount),0) from sledger l where l.supplier=s.id) due from suppliers s order by name"), "coupons": rows(c, "select * from coupons where active=1"), "pools": pools(c, True),
                "staff": rows(c, "select id, name, role, active from staff order by name"), "rooms": rows(c, "select id, name from rooms where active=1 order by name"),
                "cheques": rows(c, "select id, name, amount, way, day from cheques where state='hand' and way='in' and day<=?", str(today())), "count": to_count(c), "tomorrow": tomorrow(c)}


def tomorrow(c):
    """What the standing orders need tomorrow, to buy in tonight."""
    day = today() + timedelta(1)
    return rows(c, "select i.id, i.name, i.unit, i.loose, sum(s.qty) n from standing s join items i on i.id=s.item where instr(s.days, ?) and (s.away is null or s.away<?) group by i.id order by i.name", str(day.weekday()), str(day))


def backup():
    """One copy a day, the last 14 kept."""
    folder = DATA / "backups"
    folder.mkdir(exist_ok=True, mode=0o700)
    f = folder / f"{today()}.db"
    if not f.exists():
        with LOCK:
            con = sqlite3.connect(DATA / "shop.db")
            con.execute("vacuum into ?", (str(f),))
            con.close()
    for old in sorted(folder.glob("*.db"))[:-14]:
        old.unlink()
