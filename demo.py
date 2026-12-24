"""A made-up store with made-up people and six weeks of trade, to try every screen. Only for an empty shop.

The weeks are really lived through: a clock is set, and every bill, delivery and payment goes through the same functions as in a real shop."""
import json
import random
import sys
from datetime import datetime, time, timedelta

import bank
import books
import home
import rooms
import store

DAYS = 42
# name | pack | group | price | cost | MRP | GST | HSN | keep in stock | days until expiry | other names. A pack of "kg" is sold loose.
ITEMS = """Aashirvaad Atta|5 kg|Atta, rice, dal|285|258|299|5|1101|18|90|আটা,আশীর্বাদ আটা,ata
Aashirvaad Atta|1 kg|Atta, rice, dal|62|55|65|5|1101|30|90|আটা,আশীর্বাদ আটা,ata
Gobindobhog Rice|1 kg|Atta, rice, dal|140|122|150|5|1006|20|240|গোবিন্দভোগ চাল,gobindobhog chal
Miniket Rice|kg|Atta, rice, dal|58|51||0|1006|90||মিনিকেট চাল,miniket chal,chal
Masoor Dal|kg|Atta, rice, dal|118|102||0|0713|30||মুসুর ডাল,musur dal,masur dal
Moong Dal|500 g|Atta, rice, dal|72|63|78|5|0713|22|200|মুগ ডাল,mug dal
Fortune Mustard Oil|1 L|Oil, spices|185|171|195|5|1514|30|210|সরষের তেল,sorsher tel,sarson tel
Tata Salt|1 kg|Oil, spices|28|24.50|30|0|2501|40|500|নুন,লবণ,nun,namak
Sugar|kg|Oil, spices|48|43.50||5|1701|50||চিনি,chini
Everest Turmeric|100 g|Oil, spices|38|32|42|5|0910|18|300|হলুদ,holud,haldi
Panch Phoron|100 g|Oil, spices|25|19|28|5|0910|15|300|পাঁচফোড়ন,panch foron
Potato|kg|Fresh|24|18||0|0701|70|14|আলু,alu,aloo
Onion|kg|Fresh|36|28||0|0703|50|20|পেঁয়াজ,peyaj,pyaz
Tata Tea Gold|250 g|Tea, biscuits, snacks|165|149|175|5|0902|16|260|চা,চা পাতা,cha pata
Parle-G|800 g|Tea, biscuits, snacks|90|81|90|5|1905|26|75|পার্লে জি,parle ji
Marie Gold|250 g|Tea, biscuits, snacks|40|35|40|5|1905|20|60|মারি বিস্কুট,marie biscuit
Maggi Noodles|280 g|Tea, biscuits, snacks|58|51|60|5|1902|32|100|ম্যাগি,megi
Mukharochak Chanachur|200 g|Tea, biscuits, snacks|60|50|65|5|2106|18|58|চানাচুর,chanachur
Thums Up|750 ml|Tea, biscuits, snacks|40|35|40|40|2202|24|80|থামস আপ
Amul Milk|500 ml|Fresh|30|28|31|0|0401|20|2|দুধ,dudh
Bread|400 g|Fresh|45|40|45|0|1905|10|3|পাউরুটি,pauruti
Mishti Doi|200 g|Fresh|40|32|40|5|0403|0|3|মিষ্টি দই,doi
Surf Excel|1 kg|Home, bath|150|134|158|18|3402|15||সার্ফ,surf
Vim Bar|300 g|Home, bath|30|26|30|18|3405|28||ভিম,bhim
Lifebuoy Soap|125 g|Home, bath|40|34|42|5|3401|30|600|সাবান,saban
Colgate|200 g|Home, bath|125|108|130|5|3306|14|500|কোলগেট,টুথপেস্ট
Diwali Candle Box|12 pcs|Home, bath|90|72|99|5|3406|14||মোমবাতি
Vicks VapoRub|25 ml|Medicines|99|84|99|5|3004|10|60|ভিক্স
ORS Sachet|21 g|Medicines|22|17|23|5|3004|40|55|ওআরএস
Band-Aid|10 strips|Medicines|30|24|32|5|3005|20|700|ব্যান্ডেজ"""
PEOPLE = [("Mousumi Maity", "9800000011", "Quarter C-14, Township", "bn"), ("Imran Sheikh", "9800000012", "2nd floor, Durgachak market road", "bn"), ("Sunita Yadav", "9800000013", "Block 7, Port quarters", "hi"),
          ("Arup Jana", "9800000014", "Near Basudevpur school", "bn"), ("Priya Nair", "9800000015", "Tower B-302, Township", "en"), ("Subrata Pramanik", "9800000017", "Lane 3, Durgachak", "bn"), ("Anita Das", "9800000018", "Quarter D-2, Township", "bn")]
# what sells over the counter, and how often
OFTEN = {"Amul Milk": 9, "Bread": 5, "Miniket": 7, "Masoor": 5, "Sugar": 6, "Potato": 9, "Onion": 7, "Tata Salt": 3, "Fortune": 5, "Parle-G": 5, "Maggi": 6, "Marie": 3, "Mukharochak": 3, "Thums": 4, "Tata Tea": 3, "Everest": 2, "Panch": 1, "Aashirvaad Atta 1": 3, "Aashirvaad Atta 5": 2,
         "Moong": 2, "Gobindobhog": 1, "Surf": 2, "Vim": 3, "Lifebuoy": 4, "Colgate": 1, "ORS": 2, "Band-Aid": 1, "Vicks": 1}
REGULAR = {0: (6, ("Aashirvaad Atta 5", "Masoor", "Fortune")), 1: (8, ("Parle-G", "Tata Tea", "Sugar")), 2: (10, ("Aashirvaad Atta 1", "Moong", "Maggi")), 4: (7, ("Colgate", "Bread", "Marie")), 5: (5, ("Potato", "Onion", "Miniket")), 6: (9, ("Lifebuoy", "Sugar", "Fortune"))}


def fill():
    with store.db() as c:
        if store.one(c, "select id from items"):
            sys.exit("This shop already has items. The demo only fills an empty one.")
    real, clock = store.now, [store.now()]
    fake = lambda: clock[0]  # noqa: E731
    store.now = books.now = home.now = bank.now = rooms.now = fake
    try:
        with store.db():               # one transaction: quick, and all or nothing
            ends = live(clock, real())
    finally:
        store.now = books.now = home.now = bank.now = rooms.now = real
        store.AFTER.clear()
    print("Filled with a made-up shop. Its people are not real.")
    print(json.dumps(ends, indent=1))


def live(clock, end):
    luck, ids, info = random.Random(7), {}, {}
    today = end.date()
    at = lambda day, h, m=0: datetime.combine(day, time(h, m), end.tzinfo)  # noqa: E731
    pick = lambda n: next(v for k, v in ids.items() if k.startswith(n))  # noqa: E731
    clock[0] = at(today - timedelta(DAYS), 7)
    store.save_settings({"name": "Maa Tara Bhandar", "phone": "9800000001", "address": "Main road, Durgachak, Haldia", "place": "Haldia", "pin": "721602", "state": "19", "scale": "weight", "hours": "7 am to 9 pm, every day", "upi": "demo@upi", "fee": 20, "free_over": 500, "min": 100, "points_pct": 1, "gst": "regular", "gstin": "19ABCDE1234F1Z5"})
    for n, row in enumerate(ITEMS.split("\n")):
        name, unit, grp, price, cost, mrp, gst, hsn, keep, last, aliases = row.split("|")
        loose = unit == "kg"
        bulk = {"Maggi Noodles": (6, 56), "Vim Bar": (4, 28)}.get(name, ("", ""))
        i = store.save_item({"name": name, "unit": unit, "grp": grp, "price": price, "cost": cost, "mrp": mrp, "gst": gst, "hsn": hsn, "aliases": aliases, "loose": loose, "fresh": grp == "Fresh", "med": grp == "Medicines",
                             "code": "" if loose else barcode(890100000000 + n * 7919), "bulk_qty": bulk[0], "bulk_price": bulk[1]})["id"]
        ids[name if loose else f"{name} {unit}"] = i
        info[i] = {"cost": float(cost), "price": float(price), "keep": round(int(keep) * 1.7), "last": int(last) if last else None, "loose": loose, "from": "Haldia Dairy" if name in ("Amul Milk", "Bread", "Mishti Doi") else "Sabji Mandi" if name in ("Potato", "Onion") else "New Bengal Wholesale" if n < 13 else "Jana Distributors"}
    for name, phone, due in (("New Bengal Wholesale", "9800000031", 6400), ("Jana Distributors", "9800000032", ""), ("Haldia Dairy", "9800000033", ""), ("Sabji Mandi", "", "")):
        books.save_supplier({"name": name, "phone": phone, "due": due, "gstin": {"N": "19FGHIJ5678K1Z2", "J": "19KLMNO9012P1Z8"}.get(name[0], "")})
    books.save_money({"what": "put", "amount": 45000, "way": "bank", "note": "Start of the new book"})
    books.save_money({"what": "put", "amount": 3000, "way": "cash", "note": "Change for the drawer"})
    bank.save_loan({"name": "SBI Mudra", "amount": 60000, "rate": 10.5, "months": 24, "start": str(today - timedelta(DAYS)), "old": True})
    rooms.save_room({"name": "Godown"})
    ravi = store.join({"name": "Ravi Das", "phone": "9800000021", "upi": "ravi@upi"}, True)
    with store.db() as c:
        ravi = store.one(c, "select * from affiliates where token=?", ravi["token"])
    for name, phone, address, lang in PEOPLE:
        with store.db() as c:
            c.execute("insert into customers(token,phone,name,address,lang,created,credit,remind) values(?,?,?,?,?,?,?,1)", (store.secrets.token_urlsafe(18), phone, name, address, lang, clock[0].timestamp(), int(name[:3] in ("Mou", "Imr", "Sub"))))
            if name[0] in "SP":
                c.execute("update customers set ref=? where phone=?", (ravi["id"], phone))
    with store.db() as c:
        people = {k["name"]: k for k in store.rows(c, "select * from customers")}
        c.execute("update customers set cap=400000 where name='Imran Sheikh'")

    def left(i):
        with store.db() as c:
            return store.on_shelf(c, i)

    def buy(day, who, days_to_pay=0, share=1.0):
        lines = []
        for i, x in info.items():
            size = 1000 if x["loose"] else 1
            want = x["keep"] - left(i) / size
            if x["from"] == who and want >= max(1, x["keep"] * (0.1 if who == "Haldia Dairy" else 0.45)):
                want = round(want * share) or 1
                lines.append({"item": i, "qty": str(want), "total": f"{want * x['cost']:.2f}", "expiry": str(day + timedelta(x["last"])) if x["last"] else ""})
        if lines:
            n = sum(float(x["total"]) for x in lines)
            books.buy({"name": who, "no": f"{who[:2].upper()}-{day:%d%m}", "day": str(day), "due": str(day + timedelta(days_to_pay)) if days_to_pay else "", "lines": lines, "paid": "" if days_to_pay else f"{n:.2f}", "way": "cash"})

    names, weights = [pick(n) for n in OFTEN], list(OFTEN.values())
    for back in range(DAYS, -1, -1):
        day = today - timedelta(back)
        todo = [(at(day, 7, 5), lambda d=day: buy(d, "Haldia Dairy"))]
        if back % 4 == 2:
            todo.append((at(day, 7, 20), lambda d=day: buy(d, "Sabji Mandi")))
        if back == DAYS or (back % 4 == 1 and back > 4):
            todo += [(at(day, 11, 40), lambda d=day: buy(d, "New Bengal Wholesale", 14)), (at(day, 12, 10), lambda d=day: buy(d, "Jana Distributors", 10))]
        for _ in range(luck.randint(30, 40) + 8 * (day.weekday() == 6)):
            todo.append((at(day, luck.choice([7, 8, 8, 9, 9, 10, 11, 12, 16, 17, 18, 18, 19, 19, 20]), luck.randint(0, 59)), lambda: counter(luck, names, weights, info, people, left)))
        for n, (gap, basket) in REGULAR.items():
            if back % gap == n % gap and back:
                todo.append((at(day, 10, 15 + n), lambda n=n, basket=basket: ordered(PEOPLE[n], [(pick(x), 1000 if info[pick(x)]["loose"] else 1) for x in basket], n)))
        if back == 40:
            todo.append((at(day, 18, 5), lambda: ordered(PEOPLE[3], [(pick("ORS"), 5), (pick("Vicks"), 1), (pick("Tata Tea"), 1)], 3)))
        if day.day == 1:
            todo.append((at(day, 12, 45), lambda: books.save_money({"what": "spent", "who": "Rent", "amount": 6000, "way": "bank"})))
        if back == DAYS - 31:
            todo.append((at(day, 12, 55), lambda: bank.save_loan({"do": "pay", "id": 1, "amount": 2783, "interest": 525})))
        if day.day == 10:
            todo.append((at(day, 12, 50), lambda: books.save_money({"what": "spent", "who": "Electricity", "amount": 840, "way": "upi"})))
        if day.weekday() == 5:
            todo.append((at(day, 20, 30), lambda: books.save_money({"what": "spent", "who": "Wages", "amount": 1500, "way": "cash", "note": "Bapi, one week"})))
        if day.weekday() in (0, 3):
            todo.append((at(day, 16, 5), lambda: books.save_money({"what": "spent", "who": "Transport", "amount": luck.choice([80, 120, 150]), "way": "cash"})))
        todo.append((at(day, 11, 5), lambda: books.save_money({"what": "spent", "who": "Tea and food", "amount": luck.choice([30, 40, 50]), "way": "cash"})))
        if back % 9 == 4:
            todo.append((at(day, 18, 20), lambda: pay_khata(people["Imran Sheikh"], 0.7)))
        if back % 11 == 3:
            todo.append((at(day, 19, 10), lambda: pay_khata(people["Subrata Pramanik"], 1)))
        if back % 7 == 1:
            todo.append((at(day, 13, 15), lambda: pay_makers()))
        if back:
            todo.append((at(day, 21, 10), lambda: evening(luck)))
        for t, work in sorted(todo, key=lambda x: x[0]):
            if t < end:
                clock[0] = t
                work()
    clock[0] = end
    return extras(ids, info, pick, people, ravi, today)


def barcode(n):
    n = str(n)[:12]
    return n + str(-sum(int(x) * (3 if k % 2 else 1) for k, x in enumerate(n)) % 10)


def counter(luck, names, weights, info, people, left):
    """One sale at the counter."""
    lines = []
    for i in dict.fromkeys(luck.choices(names, weights, k=luck.choice([1, 1, 2, 2, 3, 4]))):
        qty = luck.choice([500, 1000, 1000, 1500, 2000]) if info[i]["loose"] else luck.choice([1, 1, 1, 2])
        qty = min(qty, left(i))
        if qty:
            lines.append({"item": i, "qty": qty})
    if not lines:
        return
    who = people[luck.choice(["Mousumi Maity", "Anita Das", "Subrata Pramanik", "Imran Sheikh"])] if luck.random() < .16 else None
    with store.db() as c:
        due = sum(store.amt(store.rate(i, x["qty"]), x["qty"], 1000 if i["loose"] else 1) for x in lines for i in [store.need(c, "items", x["item"], "item")])
    due = (due + 50) // 100 * 100
    part, way = {}, luck.random()
    with store.db() as c:
        room = who and who["credit"] and store.balance(c, who["id"]) + due < 250000
    if room and way < .45:
        part = {"khata": f"{due / 100:.2f}"}
    elif way > .93:
        part = {"card": f"{due / 100:.2f}"}
    elif way > .5:
        part = {"upi": f"{due / 100:.2f}"}
    store.WHO.name = luck.choice(["", "", "Bapi"])
    books.bill({"customer": who and who["id"], "lines": lines} | part)
    store.WHO.name = ""


def ordered(who, basket, n):
    """An order from home, packed and brought."""
    name, phone, address, lang = who
    with store.db() as c:
        if any(store.on_shelf(c, i) < q for i, q in basket):
            return                     # something was sold out that day
    o = store.place({"name": name, "phone": phone, "address": address, "lang": lang, "kind": "home", "pay": "cash", "items": [{"key": str(i), "qty": q} for i, q in basket]}, True)
    store.change_order({"do": "accept", "id": o["id"]})
    store.change_order({"do": "delivered", "id": o["id"], "pay": "khata" if n in (1, 5) else "upi"})
    if n in (0, 2, 4, 6):
        home.verdict({"token": o["token"], "stars": 5 if n else 4, "said": {0: "", 2: "समय पर आया", 4: "Packed well, thank you", 6: "খুব ভালো"}[n]})


def pay_khata(k, part):
    with store.db() as c:
        owed = store.balance(c, k["id"])
    if owed > 0:
        store.save_person({"do": "paid", "id": k["id"], "amount": round(owed * part / 100) or 1, "way": "upi"})


def pay_makers():
    """The bills whose day has come, from the bank."""
    with store.db() as c:
        owed = store.rows(c, "select s.id, (select coalesce(sum(amount),0) from sledger l where l.supplier=s.id) due, (select coalesce(sum(total),0) from purchases p where p.supplier=s.id and p.due>?) later from suppliers s", str(store.today()))
        bank = books.drawer(c, "bank") + books.drawer(c, "upi")
        upi = max(0, books.drawer(c, "upi"))
    if upi:
        books.save_money({"what": "move", "amount": f"{upi / 100:.2f}", "way": "upi", "to": "bank"})
    for s in owed:
        n = min(s["due"] - s["later"], bank)
        if n > 0:
            books.save_supplier({"do": "pay", "id": s["id"], "amount": f"{n / 100:.2f}", "way": "bank"})
            bank -= n


def evening(luck):
    """Old goods off the shelf, the drawer counted, the big notes to the bank."""
    with store.db() as c:
        old, has = store.rows(c, "select id, expiry from batches where qty>0 and expiry<=?", str(store.today())), books.drawer(c)
    for b in old:
        store.save_batch({"id": b["id"], "qty": 0, "expiry": b["expiry"]})
    if has > 0:
        books.count_cash({"amount": f"{max(0, has + luck.choice([0, 0, 0, 0, -1000, 500, -2000])) / 100:.2f}"})
        rest = (has - 300000) // 50000 * 50000
        if rest > 0:
            books.save_money({"what": "move", "amount": rest // 100, "way": "cash", "to": "bank"})


def extras(ids, info, pick, people, ravi, today):
    """Now: what waits for the shopkeeper this minute."""
    import doorstep
    day, first = str(today), pick("Aashirvaad Atta 5")
    store.join({"name": "Kakoli Bera", "phone": "9800000022"})
    every = "0123456"
    store.save_round({"area": "Township", "time": "10:30", "days": every, "places": 10, "host": ravi["id"]})
    store.save_round({"area": "Durgachak", "time": "17:30", "days": every, "places": 8})
    store.save_round({"area": "Township", "time": "19:00", "days": every, "places": 12, "host": ravi["id"]})
    store.save_batch({"item": pick("Maggi"), "qty": 8, "expiry": str(today + timedelta(12)), "price": 44})
    store.save_batch({"item": pick("Tata Tea"), "qty": 4, "expiry": str(today - timedelta(3))})
    store.save_batch({"item": pick("Mukharochak"), "qty": 6, "expiry": str(today + timedelta(9))})
    for x in ("Miniket", "Fortune", "Amul", "Parle-G", "Aashirvaad Atta 5", "Moong", "Masoor"):       # enough for the orders below
        store.save_batch({"item": pick(x), "qty": 12, "expiry": str(today + timedelta(info[pick(x)]["last"] or 200))})
    with store.db() as c:
        godown, makers = store.one(c, "select id from rooms")["id"], {s["name"]: s["id"] for s in store.rows(c, "select * from suppliers")}
        for n, x in enumerate(("Potato", "Onion", "Sugar", "Miniket", "Masoor"), 1):
            c.execute("update items set plu=? where id=?", (n, pick(x)))
    mixer = store.save_item({"name": "Bajaj Mixer Grinder", "unit": "500 W", "grp": "Kitchen", "price": 2450, "mrp": 3199, "gst": 18, "hsn": "8509", "serial": True, "warranty": 24, "aliases": "মিক্সি,mixi,mixer"})["id"]
    books.buy({"name": "New Bengal Wholesale", "no": "NE-MIX", "due": str(today + timedelta(14)), "room": godown, "lines": [{"item": mixer, "qty": 3, "total": 6150, "serials": "BJ500-4471\nBJ500-4472\nBJ500-4473"}, {"item": pick("Miniket"), "qty": 50, "total": 2550, "expiry": str(today + timedelta(200))}, {"item": pick("Fortune"), "qty": 12, "total": 2052, "expiry": str(today + timedelta(210))}]})
    books.bill({"customer": people["Priya Nair"]["id"], "lines": [{"item": mixer, "qty": 1, "serials": ["BJ500-4471"]}], "card": 2450})
    store.save_person({"do": "due", "id": people["Subrata Pramanik"]["id"], "amount": 1800})
    bank.write({"kind": "customer", "id": people["Subrata Pramanik"]["id"], "amount": 1800, "no": "004512", "bank": "PNB Durgachak", "day": day})
    bank.write({"kind": "supplier", "id": makers["New Bengal Wholesale"], "amount": 6400, "no": "118203", "bank": "SBI", "day": str(today + timedelta(5))})
    store.save_set({"name": "New in Haldia", "note": "The first basket for a new kitchen", "items": {first: 1, pick("Masoor"): 1000, pick("Fortune"): 1, pick("Tata Salt"): 1, pick("Sugar"): 1000, pick("Everest"): 1, pick("Vim"): 1}})
    store.save_set({"name": "Mashkabari for two", "note": "One month of basics", "items": {pick("Miniket"): 5000, first: 1, pick("Moong"): 2, pick("Fortune"): 2, pick("Sugar"): 1000, pick("Tata Tea"): 1, pick("Surf"): 1}})
    store.save_pool({"item": pick("Fortune"), "price": 178, "need": 24, "last": str(today + timedelta(4))})
    store.save_coupon({"code": "NOTUN50", "off": 50, "min": 400, "last": str(today + timedelta(30))})
    doorstep.save_staff({"name": "Bapi", "role": "counter", "password": "bapi-helps"})
    doorstep.save_staff({"name": "Rahul", "role": "rider", "password": "rahul-rides"})
    me = people["Mousumi Maity"]["token"]
    home.standing({"me": me, "do": "add", "item": pick("Amul"), "qty": 2, "days": every})
    home.standing({"me": me, "do": "add", "item": pick("Bread"), "qty": 1, "days": "025"})
    home.fridge({"me": me, "lines": [{"id": "demo-fridge-1", "w": "চিনি ১ কেজি", "key": str(pick("Sugar")), "qty": 1000}]})
    home.wait({"me": people["Anita Das"]["token"], "item": pick("Mishti"), "on": True})
    with store.db() as c:
        slot = store.upcoming(c)
    places = {"round": slot[0]["id"], "day": slot[0]["day"]}
    store.place({"name": "Debjani Pal", "phone": "9800000016", "address": "Flat 4, Ambuja Lane, Township", "lang": "bn", "kind": "home", "pay": "upi", "code": ravi["code"], "remind": True, **places,
                 "items": [{"key": str(first), "qty": 1}, {"key": str(pick("Amul")), "qty": 2}, {"key": str(pick("Parle-G")), "qty": 1}], "notes": ["পোস্ত ১০০ গ্রাম"], "note": "Please ring twice, baby sleeping"})
    o = store.place({"name": "Mousumi Maity", "phone": "9800000011", "address": "Quarter C-14, Township", "kind": "home", "pay": "khata", **places, "items": [{"key": str(pick("Miniket")), "qty": 5000}, {"key": str(pick("Fortune")), "qty": 2}]}, True)
    store.change_order({"do": "accept", "id": o["id"]})
    store.place({"name": "Sunita Yadav", "phone": "9800000013", "address": "", "kind": "pickup", "pay": "cash", "items": [{"key": str(pick("Moong")), "qty": 2}, {"key": str(pick("Masoor")), "qty": 500}]}, True)
    return {"day": day, "customer page": f"/#/hello/{me}", "referral page": f"/#/earn/{ravi['token']}", "helpers": "Bapi / bapi-helps (counter), Rahul / rahul-rides (rider)"}
