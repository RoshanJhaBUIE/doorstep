"""The pen: one written line becomes a bill, a payment, a cost or a question. Rules only, no AI, and nothing is saved here: the shop sees what was understood and says yes.

    2 atta 5 kg, 4 maggi, mousumi khata      a bill in Mousumi's khata
    mousumi paid 200 upi                     money into her khata
    arup baki 150                            an old due
    electricity 840                          money spent
    amul 1200 diya                           paid to a supplier, when Amul is one
    sugar price 50 / came 20 maggi at 44     a new price / stock that came in
    how much did I sell last week?           a report

A scanned barcode, a serial number and the label of a weighing scale go the same way.
"""
import re
from datetime import timedelta

import books
import rooms
import store
from store import Bad, one, rows, text, today

NUMBERS = {w: n for n, ws in {
    .25: "paav pav pao পোয়া পোয়া पाव", .5: "half adha aadha aadhaa আধা হাফ आधा", 1: "ek one এক একটা एक", 1.5: "dedh der দেড় দেড় डेढ़ डेढ़", 2: "do dui two duto দুই দুটো দুটি दो", 2.5: "dhai arai আড়াই আড়াই ढाई", 3: "teen tin three tinte তিন তিনটে तीन",
    4: "char chaar four charte চার চারটে चार", 5: "panch paanch five পাঁচ पाँच पांच", 6: "chhe chhoy choy six ছয় ছয় छह छः", 7: "saat seven সাত सात", 8: "aath aat eight আট आठ", 9: "nau noy nine নয় নয় नौ", 10: "das dosh ten দশ दस", 100: "sau hundred একশো एकसौ"}.items() for w in ws.split()}
ALL = lambda words: re.compile(rf"(?<![^\W_])(?:{'|'.join(sorted(map(re.escape, words.split()), key=len, reverse=True))})(?![^\W_]|[\u0981-\u09cd\u0900-\u094d])", re.I)  # noqa: E731
PAID = ALL("paid pays gave diya diye diyeche dilo dilen dila joma jama deposit deposited দিল দিলেন দিয়েছে দিয়েছে দিয়েছেন জমা दिया दिए दिये जमा")
DUE = ALL("baki baaki due owes udhar udhaar khata khatay khate credit বাকি ধার খাতা খাতায় খাতায় उधार बाकी बाक़ी खाता खाते")
SPENT = ALL("spent spend expense kharcha khoroch kharch rent bhara wages salary electricity transport petrol খরচ ভাড়া ভাড়া মাইনে বিদ্যুৎ खर्च ख़र्च खर्चा किराया वेतन बिजली")
OWN = ALL("own home myself ghar bari বাড়ি বাড়ি নিজের घर")
CAME = ALL("came arrived received elo eseche esechhe aaya aaye aya এল এলো এসেছে आया आए आये")
PRICE = ALL("price rate dam daam দাম दाम भाव")
UPI = ALL("upi gpay phonepe paytm online")
CASH = ALL("cash nagad nogod নগদ नकद नक़द")
SMALL = ALL("to ko ke ki er ne for from of the by in his her on me is was e re se ka naam name write please in er কে র এর এ को ने के का की में से रुपये rupees rupee rupaye rs taka টাকা")
ASKS = ALL("how what which who whom show report koto kotto kitna kitne kitni kaun kar kake কত কতো কে কার কোন कितना कितने कितनी कौन किसका")
CATEGORY = {"rent": "Rent", "bhara": "Rent", "ভাড়া": "Rent", "किराया": "Rent", "electricity": "Electricity", "বিদ্যুৎ": "Electricity", "बिजली": "Electricity", "wages": "Wages", "salary": "Wages", "মাইনে": "Wages", "वेतन": "Wages", "transport": "Transport", "petrol": "Transport", "tea": "Tea and food", "cha": "Tea and food", "চা": "Tea and food", "चाय": "Tea and food"}
AMOUNT = re.compile(rf"(?:₹|rs\.?\s*)?(?<![\d.])(\d+(?:\.\d{{1,2}})?)(?![\d.])(?!\s*{store.UNITS}(?![^\W\d_]))", re.I)


def numbers(line, names=()):
    """'do kilo atta' -> '2 kilo atta'. Das is ten, but not in the name of Arup Das."""
    return re.sub(r"[^\s,]+", lambda m: f"{NUMBERS[m[0].lower()]:g}" if m[0].lower() in NUMBERS and m[0].lower() not in names else m[0], line)


def whom(line, people):
    """The one person the line names, how sure, and the line without the name. A full name beats a first name; two with one first name are a question."""
    low = line.lower()
    for whole in (True, False):
        hit = []
        for p in people:
            name = p["name"] if whole else p["name"].split()[0]
            m = len(name) > 2 and re.search(rf"(?<![^\W_]){re.escape(name.lower())}(?![^\W_])", low)
            if m:
                hit.append((p, m))
        if hit:
            p, m = hit[0]
            return [x[0] for x in hit][:6], (line[:m.start()] + " " + line[m.end():]).strip()
    return [], line


def chunks(line):
    """'2 atta 4 maggi' -> ['2 atta', '4 maggi']. A bare size stays with the words before it."""
    out = []
    for part in re.split(r"[,\n;+।]|\s(?:and|aur|ebong|ar|আর|এবং|और)\s", line):
        bits = re.split(r"\s+(?=[\d.]+\s*[^\W\d])", part.strip())
        keep = []
        for b in bits:
            bare = re.fullmatch(rf"[\d.]+\s*{store.UNITS}", b.strip(), re.I)
            if keep and (bare or not re.match(r"[\d.]", keep[-1])):
                keep[-1] += " " + b
            else:
                keep.append(b)
        out += [b.strip() for b in keep if b.strip()]
    return out


def goods(line, items):
    """The items of a bill. What is not known stays as it was written."""
    out = []
    for w in chunks(line):
        i, n = store.match_line(w, items)
        if not i:
            i, n = store.match_line(numbers(w), items)
        out.append({"written": w, "item": i and i["item"], "qty": n})
    return out


def shelf(c):
    """All items to match against. At the counter the goods are in the hand, whatever the count says."""
    return [{**i, "left": 50 * i["per"]} for i in store.catalogue(c) if "expiry" not in i]


def read(b, role="owner"):
    line = text(str(b.get("text", "")).translate(store.DIGITS), 600)
    if not line:
        raise Bad("Write something first.")
    with store.db() as c:
        code = re.fullmatch(r"\d{6,14}", line)
        i = code and one(c, "select id from items where code=? and active=1", line)
        if code and not i and (x := rooms.label(c, line)):
            return {"do": "bill", "lines": [x]}
        if not i and re.fullmatch(r"(?=.*\d)[\w/.-]{3,40}", line) and (x := rooms.look(c, line)):
            return {"do": "serial", **x} if x["ord"] or x["gone"] else {"do": "bill", "lines": [{"written": line, "item": x["item"], "qty": 1, "serials": [x["no"]]}]}
        if code:
            return {"do": "bill", "lines": [{"written": line, "item": i["id"], "qty": 1}]} if i else {"do": "code", "code": line}
        people = rows(c, "select id, name, phone from customers where name<>'Removed'")
        makers = rows(c, "select id, name from suppliers") if role == "owner" else []
        items = shelf(c)
        way = "upi" if UPI.search(line) else "cash"
        if line.startswith("?") or line.endswith("?") or (ASKS.search(line) and not re.search(r"\d", line)):
            return ask(c, line, people) if role == "owner" else {"do": "unknown"}
        bare = CASH.sub(" ", UPI.sub(" ", line))
        names = {w for p in whom(bare, people + makers)[0] for w in (p["name"].lower().split() if p["name"].lower() in bare.lower() else p["name"].lower().split()[:1])}
        amount = AMOUNT.search(numbers(bare, names))
        if amount:
            rupees = amount[1]
            rest = lambda *drop: re.sub(r"\s+", " ", SMALL.sub(" ", re.sub("|".join(["₹", *(d.pattern for d in drop)]), " ", numbers(bare, names).replace(amount[0], " ", 1), flags=re.I))).strip(" .,:-")  # noqa: E731
            if PRICE.search(bare) and role == "owner":
                i, _ = store.match_line(rest(PRICE), items)
                if i:
                    return {"do": "price", "item": i["item"], "amount": rupees}
            if CAME.search(bare) and role == "owner":
                return arrived(bare, items)
            if PAID.search(bare):
                who, left = whom(rest(PAID, DUE), people)
                if who:
                    return {"do": "paid", "people": who, "amount": rupees, "way": way}
                sup, left = whom(rest(PAID), makers)
                if sup:
                    return {"do": "supplier", "supplier": sup[0], "amount": rupees, "way": way}
                return spent(rest(PAID), rupees, way)
            if OWN.search(bare) and re.search(r"\b(took|take|nilam|liya)\b|নিলাম|लिया", bare, re.I) and role == "owner":
                return {"do": "own", "amount": rupees, "way": way}
            if SPENT.search(bare):
                return spent(rest(), rupees, way)
            who, left = whom(rest(DUE), people)
            if DUE.search(bare) and who and not left:
                return {"do": "due", "people": who, "amount": rupees}
        who, left = whom(bare, people)
        khata = bool(DUE.search(left))
        lines = goods(SMALL.sub(" ", DUE.sub(" ", left)) if who else bare, items)
        if any(x["item"] for x in lines):
            return {"do": "bill", "lines": lines, "people": who, "way": "khata" if khata and who else "upi" if way == "upi" else None}
        if who:
            return {"do": "who", "people": who}
        makers_hit, _ = whom(bare, makers)
        if amount and makers_hit:
            return {"do": "supplier", "supplier": makers_hit[0], "amount": amount[1], "way": way}
        return {"do": "unknown", "lines": lines}


def spent(what, rupees, way):
    first = next((CATEGORY[w] for w in what.lower().split() if w in CATEGORY), None)
    clean = " ".join(w for w in what.split() if w.lower() not in ("spent", "spend", "expense", "kharcha", "khoroch", "kharch", "খরচ", "खर्च", "खर्चा"))
    return {"do": "spent", "who": first or "Other", "note": "" if first and clean.lower() == first.lower() else clean, "amount": rupees, "way": way}


def arrived(line, items):
    """'came 20 maggi at 44'."""
    line = numbers(CAME.sub(" ", line))
    at = re.search(r"(?:@|\bat\b|\bper\b|দরে|दर)\s*₹?\s*(\d+(?:\.\d+)?)", line, re.I)
    i, n = store.match_line(re.sub(r"\s+", " ", line.replace(at[0], " ") if at else line).strip(), [{**i, "left": 10**8} for i in items])
    if not i:
        return {"do": "unknown", "lines": [{"written": line.strip(), "item": None, "qty": 1}]}
    big = re.search(r"\b(\d{3,5})\b", line.replace(at[0], " ") if at else line)      # match_line reads counts up to 99
    return {"do": "came", "item": i["item"], "qty": int(big[1]) if big and i["per"] == 1 and not store.size(line) else n, "cost": at[1] if at else ""}


SPANS = {"yesterday": (1, 1), "kal": (1, 1), "gotokal": (1, 1), "গতকাল": (1, 1), "कल": (1, 1), "today": (0, 0), "aaj": (0, 0), "aj": (0, 0), "আজ": (0, 0), "आज": (0, 0), "week": (6, 0), "soptaho": (6, 0), "hafte": (6, 0), "সপ্তাহ": (6, 0), "हफ़्ते": (6, 0), "हफ्ते": (6, 0)}


def span(line):
    low, day = line.lower(), today()
    if m := re.search(r"last (\d{1,3}) days", low):
        return str(day - timedelta(int(m[1]) - 1)), str(day)
    if "last week" in low:
        start = day - timedelta(day.weekday() + 7)
        return str(start), str(start + timedelta(6))
    if re.search(r"last month|goto mash|গত মাস|pichle mahine|पिछले महीने", low):
        end = day.replace(day=1) - timedelta(1)
        return str(end.replace(day=1)), str(end)
    if re.search(r"\byear\b|বছর|साल", low):
        return str(day.replace(year=day.year - (day.month < 4), month=4, day=1)), str(day)
    for w in store.words(low):
        if w in SPANS:
            a, b = SPANS[w]
            return str(day - timedelta(a)), str(day - timedelta(b))
    return str(day.replace(day=1)), str(day)


def ask(c, line, people):
    """A question -> one of the reports, or one family's page. The numbers always come from the book."""
    who, _ = whom(line, people)
    if len(who) == 1:
        return {"do": "who", "people": who}
    said = set(store.words(line.lower()))
    best = max(books.REPORTS, key=lambda n: len(said & set(books.REPORTS[n][4].split())))
    first, last = span(line)
    if not said & set(books.REPORTS[best][4].split()):
        return {"do": "ask", "name": None, "first": first, "last": last}
    return {"do": "ask", "name": best, "first": first, "last": last}
