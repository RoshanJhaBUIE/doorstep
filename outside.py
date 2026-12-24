"""Three services of other companies, each with the shop's own account: Razorpay (card and online payment), MSG91 (SMS) and Shiprocket (couriers).

Nothing here runs until the owner fills in the keys. They are kept in services.json in the shop's folder, readable by the server only, and never sent to a page, the export or the log.
No call is made while the database is locked: a slow service must not stop the counter.
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlsplit

import push
import store
from store import Bad, need, now, one, rows, text

URL = {"razorpay": "https://api.razorpay.com/v1", "msg91": "https://control.msg91.com/api/v5", "shiprocket": "https://apiv2.shiprocket.in/v1/external"}
NEEDS = {"razorpay": ("user", "password"), "msg91": ("password",), "shiprocket": ("user", "password", "pickup")}
SMS = ("accepted", "out", "due")
TOKEN = {}
PAYING = [threading.Lock() for _ in range(16)]          # one link at a time for one order, however many phones tap


class NoAnswer(Bad):
    """Nobody knows if the other side did it."""


class WrongKey(Bad):
    pass


# ---- the keys

def keys():
    try:
        return json.loads((store.DATA / "services.json").read_text())
    except FileNotFoundError:
        return {}


def ready():
    """For the shop's page: what is switched on, without a single key."""
    k = keys()
    return {n: {"on": n in k, "user": k.get(n, {}).get("user", ""), "pickup": k.get(n, {}).get("pickup", ""), **({"sms": {x: k[n].get(x, "") for x in SMS}} if n == "msg91" and n in k else {})} for n in NEEDS}


def save(b):
    name = b.get("name")
    if name not in NEEDS:
        raise Bad("Pick one of the services.")
    all_ = keys()
    if b.get("remove"):
        all_.pop(name, None)
    else:
        old = all_.get(name, {})
        new = {x: text(b.get(x), 200) or old.get(x, "") for x in (*NEEDS[name], *(SMS if name == "msg91" else ()))}
        if not all(new[x] for x in NEEDS[name]):
            raise Bad("Fill in all the fields.")
        all_[name] = new
        if name == "razorpay" and old.get("user") != new["user"]:       # links of another account cannot be asked about any more
            with store.db() as c:
                c.execute("update paylinks set state='ended' where state='created'")
    TOKEN.clear()
    f = store.DATA / "services.new"
    with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
        json.dump(all_, out)
    f.replace(store.DATA / "services.json")
    return {}


def key(name):
    k = keys().get(name)
    if not k:
        raise Bad(f"{name.capitalize()} is not switched on. The owner can do that under More.")
    return k


def call(name, path, body=None, headers=None):
    req = urllib.request.Request(URL[name] + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "doorstep", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            x = json.loads(e.read())
            why = x["error"]["description"] if isinstance(x.get("error"), dict) else x.get("message") or x.get("error") or ""
        except (ValueError, KeyError, AttributeError, TypeError):
            why = ""
        if e.code == 401:
            raise WrongKey(f"{name.capitalize()} does not accept the keys. Check them under More.") from e
        if e.code >= 500:
            raise NoAnswer(f"{name.capitalize()} has a problem right now. Try again later.") from e
        raise Bad(f"{name.capitalize()} says: {str(why)[:200] or e.code}") from e
    except (OSError, ValueError) as e:
        raise NoAnswer(f"{name.capitalize()} did not answer. Try again in a minute.") from e


# ---- Razorpay: a payment link for one order. The page is Razorpay's own, so no card number ever comes near the shop.

def razor(path, body=None):
    k = key("razorpay")
    return call("razorpay", path, body, {"Authorization": "Basic " + base64.b64encode(f"{k['user']}:{k['password']}".encode()).decode()})


def pay(b):
    """The customer's button. One open link for each order and amount."""
    with store.db() as c:
        o = one(c, "select id from orders where token=?", str(b.get("token")))
    if not o:
        raise Bad("We can't find that order.")
    with PAYING[o["id"] % 16]:
        return pay_once(b)


def pay_once(b):
    with store.db() as c:
        o = one(c, "select * from orders where token=?", str(b.get("token")))
        if not o or o["status"] not in ("accepted", "out"):
            raise Bad("This order can't be paid online now. Ask the shop.")
        due, shop = o["goods"] + o["fee"] - o["disc"] - o["paid"], store.settings(c)["name"]
        old = one(c, "select * from paylinks where ord=? and state='created' and amount=?", o["id"], due)
    if due <= 0:
        raise Bad("This order is paid already.")
    if old and check(old) == "created":
        return {"url": old["url"]}
    if old:
        return {"url": None}                 # it was paid a moment ago, or has ended: the page draws itself again
    back = str(b.get("here") or "")[:300]
    x = razor("/payment_links", {"amount": due, "currency": "INR", "accept_partial": False, "reference_id": f"{o['id']}-{secrets.token_hex(4)}", "description": f"{shop}, order {o['id']}"[:200], "customer": {"name": o["name"], "contact": "+91" + o["phone"]},
                                 "notify": {"sms": False, "email": False}, "reminder_enable": False, "expire_by": int(time.time()) + 3 * 86400, **({"callback_url": back, "callback_method": "get"} if urlsplit(back).scheme == "https" else {})})
    with store.db() as c:
        c.execute("insert into paylinks values(?,?,?,?,'created',?)", (x["id"], o["id"], due, x["short_url"], now().timestamp()))
    return {"url": x["short_url"]}


def check(link):
    """Asks Razorpay itself, never the browser that came back. The money is written down once, whoever asks first."""
    x = razor("/payment_links/" + quote(link["id"], safe=""))
    state = x.get("status")
    with store.db() as c:
        c.execute("update paylinks set t=? where id=?", (now().timestamp(), link["id"]))         # when it was last asked about
    if state == "paid" and (x.get("amount_paid") != link["amount"] or x.get("currency") != "INR"):
        raise Bad("The amount Razorpay names is not the amount of the order.")
    if state not in ("paid", "expired", "cancelled"):
        return "created"
    with store.db() as c:
        if c.execute("update paylinks set state=? where id=? and state='created'", (state, link["id"])).rowcount and state == "paid":
            o = need(c, "orders", link["ord"], "order")
            c.execute("update orders set paid=paid+? where id=?", (link["amount"], o["id"]))
            c.execute("insert into ledger(customer,t,amount,what,ord) values(?,?,?,'online',?)", (o["customer"], now().timestamp(), -link["amount"], o["id"]))
            store.cash_book(c, link["amount"], "card", "khata", o["name"], f"order {o['id']}, online", o["customer"])
            push.tell(None, "Paid online", f"₹{link['amount'] / 100:g} from {o['name']}, order {o['id']}", "shop.html#/orders")
    return state


def paid(b):
    """The customer is back from the payment page."""
    with store.db() as c:
        o = one(c, "select id from orders where token=?", str(b.get("token")))
        if not o:
            raise Bad("We can't find that order.")
        links = rows(c, "select * from paylinks where ord=? and state='created'", o["id"])
    for x in links:
        check(x)
    return {}


def look():
    """Every minute: the links that are still open. A link for an order that is over is closed, so nobody pays for it later."""
    if "razorpay" not in keys():
        return
    with store.db() as c:
        links = rows(c, "select p.*, o.status from paylinks p join orders o on o.id=p.ord where p.state='created' order by p.t limit 30")
    for x in links:
        try:
            if check(x) == "created" and x["status"] not in ("accepted", "out"):
                razor(f"/payment_links/{quote(x['id'], safe='')}/cancel", {})
        except NoAnswer:
            return
        except Bad as e:
            print("razorpay:", e, flush=True)


# ---- MSG91: SMS with the shop's own templates. India's DLT rules want each text registered before it may be sent.

def sms(phone, kind, *words):
    k = key("msg91")
    if not k.get(kind):
        raise Bad("There is no template for this message yet. Add it under More.")
    out = call("msg91", "/flow", {"template_id": k[kind], "short_url": "0", "recipients": [{"mobiles": "91" + phone, **{f"VAR{n}": str(w) for n, w in enumerate(words, 1)}}]}, {"authkey": k["password"]})
    if out.get("type") != "success":
        raise Bad(f"MSG91 says: {str(out.get('message'))[:200]}")


def tell(order, status):
    """The order moved on: an SMS beside the notice, when there is a template for it. Returns at once."""
    if not keys().get("msg91", {}).get(status):
        return
    with store.db() as c:
        o, shop = need(c, "orders", order, "order"), store.settings(c)["name"]

    def go():
        try:
            sms(o["phone"], status, shop, o["id"], f"Rs {max(0, o['goods'] + o['fee'] - o['disc'] - o['paid']) / 100:g}")
        except Bad as e:
            print("sms:", e, flush=True)
    if o["phone"]:
        threading.Thread(target=go, daemon=True).start()


def remind(b):
    with store.db() as c:
        k = need(c, "customers", b.get("id"), "family")
        due, shop = store.balance(c, k["id"]), store.settings(c)["name"]
    if due <= 0 or not k["phone"]:
        raise Bad("There is nothing to remind them of.")
    sms(k["phone"], "due", shop, f"Rs {due / 100:g}")
    return {}


# ---- couriers: any courier by hand, or booked with Shiprocket

def rocket(path, body=None):
    if had := TOKEN.get("it"):
        try:
            return call("shiprocket", path, body, {"Authorization": f"Bearer {had}"})
        except WrongKey:                 # a token lives 10 days: sign in once more
            pass
    k = key("shiprocket")
    TOKEN["it"] = new = call("shiprocket", "/auth/login", {"email": k["user"], "password": k["password"]})["token"]
    return call("shiprocket", path, body, {"Authorization": f"Bearer {new}"})


def parcel(b):
    """do hand: courier and number, written by hand. prices: what each courier asks. book: takes one, which costs money. track: where it is."""
    return {"hand": by_hand, "prices": prices, "book": book, "track": track}[b["do"]](b)


def for_parcel(b):
    """The order and the family, with the address a courier needs."""
    with store.db() as c:
        o = need(c, "orders", b.get("id"), "order")
        if o["status"] not in ("accepted", "out") or o["kind"] != "home":
            raise Bad("Accept the order first. A courier takes home deliveries only.")
        place, pin, state = text(b.get("place"), 30, "the town"), store.pin(b.get("pin")), store.state(b.get("state"))
        if not pin or not state:
            raise Bad("A courier needs the PIN code and the state.")
        c.execute("update customers set place=?, pin=?, state=? where id=?", (place, pin, state, o["customer"]))
        s, lines = store.settings(c), rows(c, "select * from lines where ord=?", o["id"])
        ewb = one(c, "select ewb from papers where ord=?", o["id"])
    if not s["pin"]:
        raise Bad("Write the PIN code of the shop under More first.")
    grams = store.in_stock(b.get("weight"), {"loose": 1, "unit": "kg"}, "the weight")
    if not grams:
        raise Bad("Write the weight in kg.")
    sizes = [store.number(b.get(x) or 10, "the size in cm", 200) for x in ("long", "wide", "high")]
    return o, s, lines, {"place": place, "pin": pin, "state": store.STATES[state]}, grams / 1000, sizes, ewb and ewb["ewb"]


def prices(b):
    o, s, _, to, kg, sizes, _ = for_parcel(b)
    due = o["goods"] + o["fee"] - o["disc"] - o["paid"]
    q = {"pickup_postcode": s["pin"], "delivery_postcode": to["pin"], "weight": kg, "cod": int(o["pay"] == "cash" and due > 0), **dict(zip(("length", "breadth", "height"), sizes, strict=True))}
    got = (rocket("/courier/serviceability/?" + urlencode(q)).get("data") or {})
    out = [{"id": x["courier_company_id"], "name": x["courier_name"], "rate": round(float(x["rate"]) * 100), "days": x.get("estimated_delivery_days"), "etd": x.get("etd")} for x in (got.get("available_courier_companies") or [] if isinstance(got, dict) else []) if isinstance(x.get("rate"), (int, float))]
    if not out:
        raise Bad("No courier goes there from your PIN code.")
    return {"cod": bool(q["cod"]), "list": sorted(out, key=lambda x: x["rate"])[:8]}


def by_hand(b):
    link = text(b.get("link"), 300)
    if link and urlsplit(link).scheme not in ("https", "http"):
        raise Bad("The link begins with https://")
    with store.db() as c:
        o = need(c, "orders", b.get("id"), "order")
        if o["status"] not in ("accepted", "out", "delivered"):
            raise Bad("Accept the order first.")
        keep(c, o["id"], courier=text(b.get("courier"), 40, "the courier"), awb=text(b.get("awb"), 40, "the number on the receipt"), link=link)
        return {"out": o["status"] == "accepted"}


def keep(c, oid, **vals):
    c.execute("insert or ignore into parcels(ord,t) values(?,?)", (oid, now().timestamp()))
    c.execute(f"update parcels set {','.join(k + '=?' for k in vals)} where ord=?", (*vals.values(), oid))


def book(b):
    """Three steps at Shiprocket. The order's own number makes a second try find the first order, and Shiprocket gives a parcel only one number, so a retry never pays twice."""
    o, s, lines, to, kg, sizes, ewb = for_parcel(b)
    with store.db() as c:
        had = one(c, "select awb from parcels where ord=?", o["id"])
    if had and had["awb"]:
        raise Bad(f"This order has the number {had['awb']} already.")
    due = o["goods"] + o["fee"] - o["disc"]
    cod = o["pay"] == "cash" and not o["paid"]
    items = [{"name": f"{x['name']} {store.much(x['qty'], {'loose': 1, 'unit': x['unit']}) if x['per'] > 1 else x['unit']}".strip()[:200], "sku": f"L{x['id']}", "units": 1 if x["per"] > 1 else x["qty"], "selling_price": (store.amt(x["price"], x["qty"], x["per"]) if x["per"] > 1 else x["price"]) / 100} for x in lines]
    made = rocket("/orders/create/adhoc", {"order_id": f"D{o['id']}-{hashlib.sha256(o['token'].encode()).hexdigest()[:8]}", "order_date": now().strftime("%Y-%m-%d %H:%M"), "pickup_location": key("shiprocket")["pickup"], "billing_customer_name": o["name"], "billing_last_name": "", "billing_address": o["address"],
                                           "billing_city": to["place"], "billing_pincode": to["pin"], "billing_state": to["state"], "billing_country": "India", "billing_email": key("shiprocket")["user"], "billing_phone": o["phone"], "shipping_is_billing": True, "order_items": items,
                                           "payment_method": "COD" if cod else "Prepaid", "sub_total": due / 100, "length": sizes[0], "breadth": sizes[1], "height": sizes[2], "weight": kg})
    if not made.get("shipment_id"):
        raise Bad(f"Shiprocket did not take the order: {str(made.get('message'))[:200]}")
    with store.db() as c:
        keep(c, o["id"], shipment=str(made["shipment_id"]))
    got = rocket("/courier/assign/awb", {"shipment_id": made["shipment_id"], "courier_id": int(b["courier"]), "is_return": 0})
    data = (got.get("response") or {}).get("data") or {}
    if got.get("awb_assign_status") != 1 or not data.get("awb_code"):
        raise Bad(f"Shiprocket gave no number: {str(data.get('awb_assign_error') or got.get('message') or got.get('error') or 'look in its panel')[:200]}")
    awb = str(data["awb_code"])
    with store.db() as c:
        keep(c, o["id"], awb=awb, courier=str(data.get("courier_name") or "Courier")[:60], link="https://shiprocket.co/tracking/" + quote(awb), cost=store.paise(b.get("rate") or 0), status="booked")
    try:
        up = rocket("/courier/generate/pickup", {"shipment_id": [made["shipment_id"]], **({"eway_bill_number": ewb} if ewb else {})})
        said = f"Pickup {(up.get('response') or {}).get('pickup_scheduled_date') or 'asked for'}" if up.get("pickup_status") == 1 else "Ask for the pickup in Shiprocket"
    except Bad as e:
        said = f"Booked, but ask for the pickup in Shiprocket: {e}"
    with store.db() as c:
        keep(c, o["id"], status=said[:200])
    return {"out": o["status"] == "accepted", "awb": awb, "said": said}


def track(b):
    with store.db() as c:
        p = one(c, "select * from parcels where ord=?", int(b["id"]))
    if not p or not p["shipment"] or not p["awb"]:
        raise Bad("This parcel was not booked with Shiprocket. Open the courier’s own page.")
    x = rocket("/courier/track/awb/" + quote(p["awb"], safe="")).get("tracking_data") or {}
    first = (x.get("shipment_track") or [{}])[0]
    said = text(first.get("current_status") if x.get("track_status") == 1 else "", 80) or "No news from the courier yet"
    with store.db() as c:
        keep(c, p["ord"], status=said)
    return {"said": said}
