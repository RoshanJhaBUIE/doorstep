"""Files for the government's portals: the e-invoice (INV-01, version 1.1) and the e-way bill (bulk version 1.0.0621).

The app makes the file. The owner uploads it at einvoice1.gst.gov.in or ewaybillgst.gov.in with their own sign-in, and writes the numbers the portal gives back on the bill.
Whether a bill needs one is for the owner and the accountant to say; README.md has the limits and where they were read.
"""
import json
import re
from datetime import datetime

import books
import store
from store import Bad, need, now, one, text


def rupees(n):
    return round(abs(n) / 100, 2)


def day(t):
    return datetime.fromtimestamp(t, store.TZ).strftime("%d/%m/%Y")


def issue(c, oid):
    """The bill. Goods that still travel get their number now, because the paper must go with them."""
    o = need(c, "orders", oid, "bill")
    if o["status"] in ("accepted", "out") and not o["no"]:
        k = one(c, "select * from customers where id=?", o["customer"])
        c.execute("update orders set no=?, done=?, there=? where id=?", (store.next_no(c), now().timestamp(), store.supplied_to(k, o["kind"]), o["id"]))
        o = need(c, "orders", oid, "bill")
    if o["status"] not in ("accepted", "out", "delivered"):
        raise Bad("Only a finished bill or an accepted order can have this.")
    return o


def sides(c, o, buyer_gstin):
    """Seller and buyer, or everything that is still missing, in one message."""
    s, k = store.settings(c), one(c, "select * from customers where id=?", o["customer"] or 0) or {}
    miss = [what for ok, what in ((s["gstin"], "your GSTIN"), (s["address"], "your address"), (s["place"], "your town"), (s["pin"], "your PIN code"), (k, "the buyer: write the bill for a family or a business"),
                                  (not k or k["gstin"] or not buyer_gstin, "the buyer’s GSTIN"), (not k or k["address"] or o["address"], "the buyer’s address"), (not k or k["place"], "the buyer’s town"), (not k or k["pin"], "the buyer’s PIN code")) if not ok]
    lines = books.taxed(c, "o.id=?", o["id"])
    miss += [f"the HSN code of {x['name']}" for x in lines if len(x["hsn"]) not in (4, 6, 8)]
    if miss:
        raise Bad("Still missing: " + ", ".join(dict.fromkeys(miss)) + ".")
    home = s["gstin"][:2]
    return s, k, lines, home, lines[0]["there"] or home


def unit(x):
    return ({"kg": "KGS", "l": "LTR"}[x["unit"]], abs(x["qty"]) / 1000) if x["per"] > 1 else ("NOS", abs(x["qty"]))


def einvoice(c, oid):
    o = issue(c, oid)
    s, k, lines, home, there = sides(c, o, True)
    if s["gst"] != "regular":
        raise Bad("An e-invoice is only for a shop with a regular GST registration.")
    items = []
    for n, x in enumerate(lines, 1):
        code, qty = unit(x)
        value = rupees(x["value"])
        items.append({"SlNo": str(n), "PrdDesc": x["name"][:300], "IsServc": "N", "HsnCd": x["hsn"], "Qty": qty, "Unit": code, "UnitPrice": round(value / qty, 3), "TotAmt": value, "Discount": 0, "AssAmt": value, "GstRt": x["rate"],
                      "IgstAmt": rupees(x["igst"]), "CgstAmt": rupees(x["cgst"]), "SgstAmt": rupees(x["sgst"]), "TotItemVal": rupees(x["paid"])})
    total = lambda key: rupees(sum(x[key] for x in lines))  # noqa: E731
    out = {"Version": "1.1", "TranDtls": {"TaxSch": "GST", "SupTyp": "B2B", "RegRev": "N", "IgstOnIntra": "N"}, "DocDtls": {"Typ": "CRN" if o["kind"] == "return" else "INV", "No": o["no"], "Dt": day(o["done"])},
           "SellerDtls": {"Gstin": s["gstin"], "LglNm": s["name"][:100], "Addr1": s["address"][:100], "Loc": s["place"][:50], "Pin": int(s["pin"]), "Stcd": home},
           "BuyerDtls": {"Gstin": k["gstin"], "LglNm": k["name"][:100], "Pos": there, "Addr1": (k["address"] or o["address"])[:100], "Loc": k["place"][:100], "Pin": int(k["pin"]), "Stcd": there},
           "ItemList": items, "ValDtls": {"AssVal": total("value"), "CgstVal": total("cgst"), "SgstVal": total("sgst"), "IgstVal": total("igst"), "Discount": 0, "OthChrg": 0, "RndOffAmt": 0, "TotInvVal": total("paid")}}
    if o["kind"] == "return":
        first = need(c, "orders", o["back"], "bill")
        out["RefDtls"] = {"PrecDocDtls": [{"InvNo": first["no"], "InvDt": day(first["done"])}]}
    return {"name": f"einvoice-{o['no'].replace('/', '-')}.json", "file": [out]}


def plain(v, most, also="@#,&"):
    """The e-way portal takes English letters, digits and a few signs. A name in Bengali becomes empty, which it allows."""
    return re.sub(r"\s+", " ", re.sub(rf"[^A-Za-z0-9 ./{also}-]", " ", v)).strip()[:most].strip()


PLATE = r"[A-Z]{2}\d{1,3}[A-Z]{0,3}\d{4}|[A-Z]{3}\d{4}|(DF|TM|TR|BP|NP)[A-Z0-9]{6}"


def eway(c, b):
    o = issue(c, b.get("id"))
    if o["kind"] == "return":
        raise Bad("Goods that come back travel with the first e-way bill or a challan. Ask your accountant.")
    s, k, lines, home, there = sides(c, o, False)
    if s["gst"] == "none":
        raise Bad("Fill in how the shop is registered for GST first.")
    if odd := [x["name"] for x in lines if len(x["hsn"]) == 6]:
        raise Bad(f"The e-way portal wants an HSN code of 4 or 8 digits: {', '.join(dict.fromkeys(odd))}.")
    car, carrier = re.sub(r"[^A-Z0-9]", "", str(b.get("vehicle") or "").upper()), store.gstin(b.get("carrier_id")) if str(b.get("carrier_id") or "").strip() else ""
    if car and not re.fullmatch(PLATE, car):
        raise Bad("Write the vehicle number as on its plate, for example WB30A1234.")
    if not car and not carrier:
        raise Bad("Write the vehicle number, or the GSTIN of the transporter.")
    far = store.number(b.get("far") or 0, "the distance in km", 4000)
    if not far:
        raise Bad("Write the distance in km. The portal asks for it.")
    c.execute("insert into papers(ord,trip) values(?,?) on conflict do update set trip=excluded.trip", (o["id"], json.dumps({"vehicle": car, "carrier": text(b.get("carrier"), 60), "carrier_id": carrier, "far": far})))
    away = any(x["igst"] for x in lines)
    items, total = [], {"value": 0, "cgst": 0, "sgst": 0, "igst": 0, "paid": 0}
    for n, x in enumerate(lines, 1):
        code, qty = unit(x)
        items.append({"itemNo": n, "productName": plain(x["name"], 100), "productDesc": plain(x["name"], 100), "hsnCode": x["hsn"], "quantity": qty, "qtyUnit": code, "taxableAmount": rupees(x["value"]),
                      "cgstRate": 0 if away else x["rate"] / 2, "sgstRate": 0 if away else x["rate"] / 2, "igstRate": x["rate"] if away else 0, "cessRate": 0, "cessNonAdvol": 0})
        for key in total:
            total[key] += x[key]
    main = max(lines, key=lambda x: x["value"])
    one_bill = {"userGstin": s["gstin"], "supplyType": "O", "subSupplyType": 1, "subSupplyDesc": "", "docType": "INV" if s["gst"] == "regular" and any(x["rate"] for x in lines) else "BIL", "docNo": o["no"], "docDate": day(o["done"]), "transType": 1,
                "fromGstin": s["gstin"], "fromTrdName": plain(s["name"], 100, ""), "fromAddr1": plain(s["address"], 120), "fromAddr2": "", "fromPlace": plain(s["place"], 50), "fromPincode": int(s["pin"]), "fromStateCode": int(home), "actualFromStateCode": int(home),
                "toGstin": k["gstin"] or "URP", "toTrdName": plain(k["name"], 100, ""), "toAddr1": plain(o["address"] or k["address"], 120), "toAddr2": "", "toPlace": plain(k["place"], 50), "toPincode": int(k["pin"]), "toStateCode": int(there), "actualToStateCode": int(k["state"] or there),
                "totalValue": rupees(total["value"]), "cgstValue": rupees(total["cgst"]), "sgstValue": rupees(total["sgst"]), "igstValue": rupees(total["igst"]), "cessValue": 0, "TotNonAdvolVal": 0, "OthValue": 0, "totInvValue": rupees(total["paid"]),
                "transMode": 1, "transDistance": far, "transporterName": plain(text(b.get("carrier"), 60), 25), "transporterId": carrier, "transDocNo": "", "transDocDate": "", "vehicleNo": car, "vehicleType": "R", "mainHsnCode": main["hsn"], "itemList": items}
    return {"name": f"eway-{o['no'].replace('/', '-')}.json", "file": {"version": "1.0.0621", "billLists": [one_bill]}}


def numbers(c, b):
    """What the portals gave back."""
    o = need(c, "orders", b.get("id"), "bill")
    irn, ewb = re.sub(r"\s", "", str(b.get("irn") or "")).lower(), re.sub(r"\D", "", str(b.get("ewb") or ""))
    if irn and not re.fullmatch(r"[0-9a-f]{64}", irn):
        raise Bad("An IRN has 64 letters and digits. Copy it from the portal’s file.")
    if ewb and len(ewb) not in (12, 14):          # 14 from 1 January 2027
        raise Bad("An e-way bill number has 12 digits, or 14 from January 2027.")
    vals = (irn, re.sub(r"\D", "", str(b.get("ack") or ""))[:20], text(b.get("ack_day"), 20), text(b.get("qr"), 2500), ewb, text(b.get("ewb_day"), 20))
    c.execute("insert into papers(ord,irn,ack,ack_day,qr,ewb,ewb_day) values(?,?,?,?,?,?,?) on conflict do update set irn=excluded.irn, ack=excluded.ack, ack_day=excluded.ack_day, qr=excluded.qr, ewb=excluded.ewb, ewb_day=excluded.ewb_day", (o["id"], *vals))
    return {}


def save(b):
    with store.db() as c:
        return {"einvoice": lambda: einvoice(c, b.get("id")), "eway": lambda: eway(c, b), "numbers": lambda: numbers(c, b)}[b["do"]]()
