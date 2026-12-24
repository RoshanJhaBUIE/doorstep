"""Doorstep: a neighbourhood store on its customers' phones.

    python3 doorstep.py password        set the shop's password (asked, never shown)
    python3 doorstep.py serve [8799]    the app: customers at /, the shop at /shop.html
    python3 doorstep.py demo            fill an empty shop with a made-up one to try things on
    python3 doorstep.py add maa-tara    one more shop on this server: its own folder, port and password
    python3 doorstep.py shops           the shops on this server

DOORSTEP_DATA is the folder of one shop. The shops made with `add` live side by side in DOORSTEP_SHOPS (default ~/.local/share/doorstep-shops).
"""
import base64
import getpass
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import ai
import bank
import books
import home
import outside
import papers
import pen
import push
import rooms
import store
from store import Bad

HERE = Path(__file__).parent
MAX_POST = 6_000_000
CSP = ("default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data: blob:; worker-src 'self'; "
       "manifest-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json"}
WEEKS = 14 * 86400
GUESS = threading.Lock()
NEWS = {"accepted": {"en": "Your list is being packed.", "bn": "আপনার ফর্দ গোছানো হচ্ছে।", "hi": "आपका सामान पैक हो रहा है।"},
        "asking": {"en": "The shop has a question about your list.", "bn": "আপনার ফর্দ নিয়ে দোকানের একটা প্রশ্ন আছে।", "hi": "आपकी लिस्ट के बारे में दुकान का एक सवाल है।"},
        "out": {"en": "Your order is on its way.", "bn": "আপনার অর্ডার রওনা দিয়েছে।", "hi": "आपका ऑर्डर निकल चुका है।"},
        "rejected": {"en": "The shop can't take this order.", "bn": "দোকান এই অর্ডারটা নিতে পারছে না।", "hi": "दुकान यह ऑर्डर नहीं ले सकती।"},
        "cancelled": {"en": "This order was cancelled.", "bn": "অর্ডারটা বাতিল হয়েছে।", "hi": "यह ऑर्डर रद्द हो गया।"},
        "para": {"en": "The para price is reached: {name} is now {price}.", "bn": "পাড়ার দাম হয়ে গেছে: {name} এখন {price}।", "hi": "पाड़ा भाव मिल गया: {name} अब {price}।"},
        "back": {"en": "{name} is back in the shop.", "bn": "{name} আবার দোকানে এসেছে।", "hi": "{name} फिर दुकान में आ गया।"},
        "standing": {"en": "Tomorrow's standing order is written down.", "bn": "কালকের বাঁধা অর্ডার লেখা হয়েছে।", "hi": "कल का बँधा ऑर्डर लिख लिया गया।"},
        "med": {"en": "{name} expires on {day}.", "bn": "{name}: মেয়াদ শেষ {day}।", "hi": "{name}: एक्सपायरी {day}।"}}


# ---- what the web can ask for

def front(q):
    with store.db() as c:
        return {**store.shop_front(c, q.get("me")), "ai": ai.READY, "push": push.public_key(), "online": outside.ready()["razorpay"]["on"]}


def order(b):
    out = store.place(b)
    if "total" in out:
        push.tell(None, "New order", f"₹{out['total'] / 100:g} from {store.text(b.get('name'), 40)}", "shop.html#/orders")
        pooled()
    return out


def answered(b):
    out = store.customer_answer(b)
    if b["do"] != "cancel":
        push.tell(None, "The customer answered", f"Order {out['id']} is {'ready to pack' if out['status'] == 'accepted' else 'cancelled'}.", "shop.html#/orders")
    return out


def changed(b):
    out = store.change_order(b)
    if out["status"] in NEWS:
        with store.db() as c:
            lang, shop = store.one(c, "select lang from customers where id=?", out["customer"])["lang"], store.settings(c)["name"]
        push.tell(out["customer"], shop, NEWS[out["status"]][lang], f"./#/order/{out['token']}")
    outside.tell(out["order"], out["status"])
    pooled()
    return out


def parcel(b):
    """A parcel with a number is on its way: the family hears so."""
    out = outside.parcel(b)
    if out.get("out"):
        changed({"id": b["id"], "do": "out"})
    return out


def billed(b):
    out = books.bill(b)
    pooled()
    return out


def tell_family(customer, what, url="./", **fill):
    with store.db() as c:
        k, shop = store.one(c, "select lang from customers where id=?", customer), store.settings(c)["name"]
    push.tell(customer, shop, NEWS[what][k["lang"]].format(**fill), url)


def pooled():
    for customer, name, price in store.settle_pools():
        tell_family(customer, "para", "./#/shelf", name=name, price=f"₹{price / 100:g}")


def verdict(b):
    out = home.verdict(b)
    if out.get("trouble"):
        push.tell(None, "Something was wrong with an order", store.text(b["trouble"], 80), "shop.html#/orders")
    return out


def purchase_photo(b):
    """A supplier's bill, read into lines the shop checks before anything is saved."""
    photo = picture(b)
    if not photo:
        raise Bad("Take a photo of the bill first.")
    got = with_ai(ai.read_bill, photo)
    with store.db() as c:
        items = pen.shelf(c)
        known = store.rows(c, "select id, name, gstin from suppliers")
    sup = next((s for s in known if got["gstin"] and s["gstin"] == got["gstin"]), None) or next((s for s in known if s["name"].lower() == got["supplier"].lower()), None)
    lines = []
    for x in got["lines"]:
        i, _ = store.match_read(x["written"], x["names"], x["size"], items)
        lines.append({**x, "item": i and i["item"]})
    return {**got, "supplier_id": sup and sup["id"], "lines": lines}


def item_photo(b):
    return store.item_photo(b, base64.b64decode(p) if (p := picture(b)) else None)


def stocked(fn):
    """Stock came in: whoever waited for it hears so."""
    def go(b):
        out = fn(b)
        for customer, name in home.came_back():
            tell_family(customer, "back", "./#/shelf", name=name)
        return out
    return go


def once(fn):
    """A form sent again because its answer got lost on the way gets the first answer, and nothing is written twice."""
    def go(b):
        key = getattr(store.WHO, "once", "")
        if not key:
            return fn(b)
        with store.db() as c:
            had = store.one(c, "select out from written where key=?", key)
            if had:
                return json.loads(had["out"])
            out = fn(b)
            c.execute("insert into written values(?,?,?)", (key, store.now().timestamp(), json.dumps(out)))
            return out
    return go


def picture(b):
    if not b.get("photo"):
        return None
    try:
        jpeg = base64.b64decode(b["photo"], validate=True)
    except ValueError as e:
        raise Bad("That photo can't be used.") from e
    if not jpeg.startswith(b"\xff\xd8\xff"):
        raise Bad("That photo can't be used.")
    return b["photo"]


def with_ai(fn, *a):
    with store.db() as c:
        limit = store.settings(c)["ai_daily"]
    if not ai.READY:
        raise Bad("Reading photos is not switched on in this shop yet. Type your list instead.")
    if not store.count("ai", limit):   # shortcut: one limit for everybody, so one person can use it up; count per household when that happens
        raise Bad("Too many photos were read today. Type your list instead.")
    try:
        return fn(*a)
    except ai.Unread as e:
        print("ai:", e, flush=True)
        raise Bad("That could not be read. Take the photo closer and in better light, or type the list.") from e


def read(b):
    """Lines of text are matched here. Claude reads a photo and the lines that are left, and what it read is matched here too."""
    with store.db() as c:
        items = [i for i in store.catalogue(c) if "expiry" not in i]

    def found(lines):
        out = []
        for x in lines:
            if written := store.text(x["written"], 120):
                i, n = store.match_read(written, x["names"], x["amount"], items)
                out.append({"written": written, "key": i["key"] if i else None, "qty": n, **({} if x.get("sure", True) else {"check": True})})
        return out
    if photo := picture(b):
        return {"lines": found(with_ai(ai.read_list, "", photo, lambda x: found([x])[0]["key"]))}
    out = found({"written": x, "names": [], "amount": ""} for x in str(b.get("text", ""))[:6000].splitlines()[:100])
    left = [x["written"] for x in out if not x["key"]]
    if left and ai.READY:
        try:
            again = found(with_ai(ai.read_list, "\n".join(left)))
        except Bad:
            return {"lines": out}
        spot = next(n for n, x in enumerate(out) if not x["key"])
        out = [x for x in out if x["key"]]
        out[spot:spot] = again
    return {"lines": out}


def shelf(b):
    if photo := picture(b):
        out = store.save_shelf(b, base64.b64decode(photo))
        if ai.READY:
            with store.db() as c:
                items = [{**i, "left": 1} for i in store.catalogue(c) if "expiry" not in i]      # a sold-out packet is marked too
            try:
                packs = [(store.match_read("", p["names"], p["size"], items)[0], p) for p in with_ai(ai.read_shelf, photo)]
                store.save_shelf({"id": out["id"], "spots": [{**p, "item": i["item"]} for i, p in packs if i]})
            except Bad:
                out["unread"] = True
        return out
    return store.save_shelf(b)


def me_push(b):
    with store.db() as c:
        k = store.one(c, "select id from customers where token=?", str(b.get("me")))
    if not k:
        raise Bad("Ask the shop for the link to your page.")
    return push.subscribe(b, k["id"])


def joined(b):
    out = store.join(b)
    push.tell(None, "Someone wants to refer customers", out["name"], "shop.html#/referrals")
    return out


def look(fn):
    """A read with an open database."""
    def go(q):
        with store.db() as c:
            return fn(c, q)
    return go


def long_read(fn):
    def go(q):
        with store.db(alone=False):
            return fn(q)
    return go


def for_role(fn):
    fn.role = True          # gets the role of who asks as a second argument
    return fn


@for_role
def everything(q, role):
    return {**store.back_office(role), "role": role, "who": store.by(), "ai": ai.READY, "push": push.public_key(), "services": outside.ready() if role == "owner" else {n: {"on": x["on"], "sms": {k: bool(v) for k, v in x.get("sms", {}).items()}} for n, x in outside.ready().items()}}


@for_role
def the_day(q, role):
    """The counter sees today's bills, to print one again or take goods back. The money is the owner's."""
    if role == "owner":
        return books.day_page(store.expiry(q.get("day")) or str(store.today()))
    out = books.day_page(str(store.today()))
    return {**out, "money": [], "ways": {}, "drawer": None, "khata": None, "bought": [], "closed": None}


@for_role
def order_step(b, role):
    if role == "rider" and b.get("do") != "delivered":
        raise Bad("Only the shop can do that.")
    return changed(b)


@for_role
def about_person(b, role):
    if role != "owner" and b.get("do") not in ("paid", "nudged"):
        raise Bad("Only the owner can do that.")
    if b.get("do") == "paid" and b.get("way") == "cheque":
        return once(bank.write)({**b, "kind": "customer"})
    return once(store.save_person)(b)


@for_role
def written(b, role):
    return pen.read(b, role)


GETS = {"/api/front": front, "/api/order": lambda q: store.customer_order(q.get("token")), "/api/affiliate": lambda q: store.affiliate_page(q.get("token"))}
POSTS = {"/api/order": order, "/api/order/answer": answered, "/api/order/verdict": verdict, "/api/order/pay": outside.pay, "/api/order/paid": outside.paid, "/api/read": read, "/api/me": store.save_me, "/api/me/push": me_push, "/api/join": joined,
         "/api/code": store.check_code, "/api/fridge": home.fridge, "/api/standing": home.standing, "/api/wait": home.wait}
OWNER, COUNTER, RIDER = {"owner"}, {"owner", "counter"}, {"owner", "counter", "rider"}
# path: (who may, what it does). Every change goes into the record of who did what; READING changes nothing.
SHOP_GETS = {"/api/shop/all": (RIDER, everything), "/api/shop/day": (COUNTER, the_day), "/api/shop/bill": (COUNTER, look(lambda c, q: books.whole(c, q.get("id")))), "/api/shop/person": (COUNTER, lambda q: store.person(q.get("id"))),
             "/api/shop/report": (OWNER, long_read(books.report)), "/api/shop/supplier": (OWNER, lambda q: books.supplier_page(q.get("id"))), "/api/shop/bank": (OWNER, bank.page), "/api/shop/serials": (COUNTER, look(lambda c, q: store.rows(c, "select id, no from serials where item=? and ord is null and gone is null order by no", int(q.get("item") or 0)))), "/api/shop/states": (COUNTER, lambda q: store.STATES), "/api/shop/ahead": (OWNER, look(lambda c, q: {"days": books.ahead(c)}))}
READING = ("/api/shop/pen", "/api/shop/push", "/api/shop/purchase/photo")
SHOP_POSTS = {"/api/shop/order": (RIDER, order_step), "/api/shop/push": (RIDER, push.subscribe),
              "/api/shop/pen": (COUNTER, written), "/api/shop/bill": (COUNTER, billed), "/api/shop/return": (COUNTER, stocked(once(books.take_back))), "/api/shop/phone": (COUNTER, lambda b: store.place(b, True)), "/api/shop/count": (COUNTER, store.save_count),
              "/api/shop/person": (COUNTER, about_person), "/api/shop/person/add": (COUNTER, store.add_person), "/api/shop/sorted": (COUNTER, home.sorted_out),
              "/api/shop/move": (COUNTER, once(rooms.move)), "/api/shop/room": (OWNER, once(rooms.save_room)), "/api/shop/serial": (COUNTER, once(rooms.save_serials)), "/api/shop/parcel": (COUNTER, parcel), "/api/shop/remind": (COUNTER, outside.remind),
              "/api/shop/cheque": (OWNER, once(bank.save_cheque)), "/api/shop/loan": (OWNER, once(bank.save_loan)), "/api/shop/paper": (OWNER, papers.save), "/api/shop/service": (OWNER, outside.save),
              "/api/shop/void": (OWNER, books.void), "/api/shop/item": (OWNER, stocked(once(store.save_item))), "/api/shop/item/photo": (OWNER, item_photo), "/api/shop/batch": (OWNER, stocked(once(store.save_batch))), "/api/shop/import": (OWNER, stocked(store.import_sheet)),
              "/api/shop/supplier": (OWNER, once(books.save_supplier)), "/api/shop/purchase": (OWNER, stocked(once(books.buy))), "/api/shop/purchase/photo": (OWNER, purchase_photo), "/api/shop/purchase/back": (OWNER, once(books.send_back)),
              "/api/shop/money": (OWNER, once(books.save_money)), "/api/shop/close": (OWNER, once(books.count_cash)), "/api/shop/coupon": (OWNER, store.save_coupon), "/api/shop/pool": (OWNER, store.save_pool), "/api/shop/staff": (OWNER, lambda b: save_staff(b)),
              "/api/shop/affiliate": (OWNER, store.save_affiliate), "/api/shop/settings": (OWNER, store.save_settings), "/api/shop/round": (OWNER, store.save_round), "/api/shop/set": (OWNER, store.save_set), "/api/shop/shelf": (OWNER, shelf)}


# ---- the shop's sign-in

def scramble(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26).hex()


def set_password(password):
    if len(password) < 8:
        sys.exit("Use 8 characters or more.")
    salt = os.urandom(16)
    f = store.DATA / "password"
    f.write_text(f"{salt.hex()} {scramble(password, salt)}")
    f.chmod(0o600)
    with store.db() as c:
        c.execute("delete from sessions")


def save_staff(b):
    """A helper signs in with a name and a password of their own, and sees only what the work needs."""
    with store.db() as c:
        if b.get("id"):
            k = store.need(c, "staff", b["id"], "person")
            c.execute("update staff set active=? where id=?", (int(bool(b.get("on"))), k["id"]))
            c.execute("delete from sessions where staff=?", (k["id"],))
            return {}
        name, word = store.text(b.get("name"), 30, "the name"), str(b.get("password") or "")
        if b.get("role") not in ("counter", "rider"):
            raise Bad("Pick what this person does.")
        if len(word) < 8:
            raise Bad("Use 8 characters or more for the password.")
        salt = os.urandom(16)
        old = store.one(c, "select id from staff where name=?", name)
        if old:
            c.execute("delete from sessions where staff=?", (old["id"],))
            c.execute("update staff set role=?, salt=?, hash=?, active=1 where id=?", (b["role"], salt.hex(), scramble(word, salt), old["id"]))
        else:
            c.execute("insert into staff(name,role,salt,hash) values(?,?,?,?)", (name, b["role"], salt.hex(), scramble(word, salt)))
    return {}


def sign_in(password, name=""):
    staff = None
    with GUESS:                        # one try a second for the whole world
        time.sleep(1)
        if name := store.text(name, 30):
            with store.db() as c:
                staff = store.one(c, "select * from staff where name=? and active=1", name)
            salt, good = (staff["salt"], staff["hash"]) if staff else ("00" * 16, "")
        else:
            try:
                salt, good = (store.DATA / "password").read_text().split()
            except FileNotFoundError as e:
                raise Bad("No password is set. Run: python3 doorstep.py password") from e
        if not secrets.compare_digest(scramble(str(password), bytes.fromhex(salt)), good):
            raise Bad("That name and password do not fit." if name else "That is not the password.")
    token = secrets.token_urlsafe(32)
    with store.db() as c:
        c.execute("delete from sessions where until<?", (time.time(),))
        c.execute("insert into sessions(hash,until,staff) values(?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), time.time() + WEEKS, staff and staff["id"]))
    return token


# ---- server

COOKIE = "doorstep-" + hashlib.sha256(str(store.DATA).encode()).hexdigest()[:8]      # shops under one address keep apart


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "doorstep", "", 60

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", cache="no-store", **headers):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                     "Referrer-Policy": "no-referrer", "Cache-Control": cache, **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def session(self):
        try:
            m = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            return None
        return m and hashlib.sha256(m.value.encode()).hexdigest()

    def role(self):
        """owner, counter, rider, or None. The name goes on the bills this request writes."""
        with store.db() as c:
            x = store.one(c, "select s.staff, k.name, k.role from sessions s left join staff k on k.id=s.staff where s.hash=? and s.until>?", self.session() or "", time.time())
        store.WHO.name = "" if not x else x["name"] if x["staff"] else "Owner"
        return x and (x["role"] if x["staff"] else "owner")

    def shop(self, may, fn, arg):
        role = self.role()
        if not role:
            return self.send(401, {"error": "Sign in first."})
        if role not in may:
            return self.send(403, {"error": "Only the owner can do that."})
        self.answer((lambda a: fn(a, role)) if getattr(fn, "role", False) else fn, arg, self.command == "POST" and self.path not in READING)

    def answer(self, fn, arg, record=False):
        try:
            out = fn(arg)
            if record:
                books.note(self.path.split("/shop/")[-1], arg)
            self.send(200, out)
        except Bad as e:
            self.send(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001  whatever went wrong, the phone gets an answer and the log the reason
            print("bad request:", self.path.split("?")[0], repr(e), flush=True)
            self.send(400, {"error": "That did not work. Reload the page and try again."})

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        store.WHO.name = ""
        if u.path in GETS:
            return self.answer(GETS[u.path], q)
        if u.path in SHOP_GETS:
            return self.shop(*SHOP_GETS[u.path], q)
        if u.path == "/api/shop/export":
            if self.role() != "owner":
                return self.send(401, {"error": "Sign in first."})
            return self.send(200, books.export(), "application/zip", Content_Disposition=f'attachment; filename="shop-{store.today()}.zip"')
        if re.fullmatch(r"/photos/[0-9a-f]{24}\.jpg", u.path):
            f = store.DATA / u.path[1:]
            return self.send(200, f.read_bytes(), "image/jpeg", "public, max-age=2592000, immutable") if f.is_file() else self.send(404, {"error": "not found"})
        web = (HERE / "web").resolve()
        f = (web / (u.path.lstrip("/") or "index.html")).resolve()
        if not f.is_relative_to(web) or not f.is_file() or f.suffix not in TYPES:
            return self.send(404, {"error": "not found"})
        self.send(200, f.read_bytes(), TYPES[f.suffix], "public, max-age=2592000" if f.suffix == ".woff2" else "no-cache")

    def do_POST(self):
        path, size = urlsplit(self.path).path, self.headers.get("Content-Length", "")
        if urlsplit(self.headers.get("Origin", "")).netloc != self.headers.get("Host"):
            self.close_connection = True
            return self.send(403, {"error": "refused"})
        if not size.isdigit() or int(size) > MAX_POST:
            self.close_connection = True
            return self.send(413, {"error": "That file is too large."})
        try:
            body = json.loads(self.rfile.read(int(size)))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.send(400, {"error": "That did not work. Reload the page and try again."})
        store.WHO.name = ""
        if path in POSTS:
            return self.answer(POSTS[path], body)
        if path == "/api/signin":
            try:
                token = sign_in(body.get("password", ""), body.get("name", ""))
            except Bad as e:
                return self.send(400, {"error": str(e)})
            safe = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return self.send(200, {}, Set_Cookie=f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={WEEKS}{safe}")
        if path == "/api/signout":
            with store.db() as c:
                c.execute("delete from sessions where hash=?", (self.session() or "",))
            return self.send(200, {})
        if path not in SHOP_POSTS:
            return self.send(404, {"error": "not found"})
        key = store.text(body.pop("once", ""), 64)
        store.WHO.once = key and f"{path} {key}"
        self.shop(*SHOP_POSTS[path], body)


# ---- once a day

def daily():
    hour = store.now().hour
    with store.db() as c:
        evening = store.settings(c)["evening"]
    if hour >= 9 and store.count("morning", 1):
        store.backup()
        with store.db() as c:
            near, meds = store.newly_expiring(c), store.newly_expiring(c, "meds")
            langs = {k["id"]: k["lang"] for k in store.rows(c, "select id, lang from customers")}
            shop = store.settings(c)["name"]
        if near:
            first = near[0]
            when = "has expired" if store.days_left(first["expiry"]) < 0 else f"expires {first['expiry']}"
            push.tell(None, "Stock that expires soon", f"{first['name']} {when}" + (f", and {len(near) - 1} more" if len(near) > 1 else ""), "shop.html#/expiry")
        pooled()
        home.clean_away()
        for m in meds:
            push.tell(m["customer"], shop, NEWS["med"][langs[m["customer"]]].format(name=m["name"], day=m["expiry"]), "./#/me")
    if hour >= evening and store.count("evening", 1):
        for customer, token, _ in home.make_standing():
            tell_family(customer, "standing", f"./#/order/{token}")
        with store.db() as c:
            s, buy, near = store.day_sums(c), store.reorder(c), store.expiring(c, 30)
        push.tell(None, "Your day", f"{s['n']} orders, ₹{s['money'] / 100:g}. {len(buy)} items to reorder, {len(near)} expiring within 30 days.", "shop.html#/today")


def clock():
    while True:
        for work in (daily, outside.look):
            try:
                work()
            except Exception as e:  # noqa: BLE001  the clock must keep going whatever one day brings
                print(work.__name__ + ":", repr(e), flush=True)
        time.sleep(60)


# ---- many shops: one folder, one process and one port each, so a shop can never see or break another

SHOPS = Path(os.environ.get("DOORSTEP_SHOPS", Path.home() / ".local/share/doorstep-shops"))


def add_shop(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,30}", name):
        sys.exit("Use small letters, digits and - for the shop's short name, for example maa-tara.")
    here = SHOPS / name
    if here.exists():
        sys.exit(f"{name} is there already: {here}")
    port = max((int(f.read_text()) for f in SHOPS.glob("*/port")), default=8800) + 1
    word = getpass.getpass(f"Password for {name}: ") if sys.stdin.isatty() else sys.stdin.readline().strip()
    if len(word) < 8:
        sys.exit("Use 8 characters or more.")
    store.DATA = here
    store.setup()
    (here / "port").write_text(str(port))
    set_password(word)
    print(f"{name} has the folder {here} and the port {port}. Start it:\n  systemctl --user enable --now doorstep@{name}\nThen give it an address: see deploy/Caddyfile.example.")


def port():
    f = store.DATA / "port"
    return int(sys.argv[2]) if sys.argv[2:] else int(f.read_text()) if f.exists() else 8799


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["add"] and sys.argv[2:]:
        sys.exit(add_shop(sys.argv[2]))
    if sys.argv[1:2] == ["shops"]:
        for f in sorted(SHOPS.glob("*/port")):
            print(f"{f.parent.name:30} {f.read_text()}")
        sys.exit()
    store.setup()
    if sys.argv[1:2] == ["serve"]:
        threading.Thread(target=clock, daemon=True).start()
        ThreadingHTTPServer(("127.0.0.1", port()), Handler).serve_forever()
    elif sys.argv[1:2] == ["password"]:
        set_password(getpass.getpass("New password for the shop: "))
        print("Saved. Every device has to sign in again.")
    elif sys.argv[1:2] == ["demo"]:
        import demo
        demo.fill()
    else:
        sys.exit(__doc__)
