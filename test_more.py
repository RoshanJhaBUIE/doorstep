"""python3 -m unittest -q test_more   Store rooms, serial numbers, cheques, loans, tax files, cards, SMS, couriers and scales. No other company is called."""
import json
import unittest
from datetime import timedelta
from unittest import mock

import test_doorstep as base  # first: it points the app at an empty folder
import bank
import books
import doorstep
import outside
import papers
import pen
import rooms
import store
from store import Bad

day = base.day
OFFICIAL = set("""userGstin supplyType subSupplyType subSupplyDesc docType docNo docDate transType fromTrdName fromGstin fromAddr1 fromAddr2 fromPlace fromPincode fromStateCode actualFromStateCode toTrdName toGstin toAddr1 toAddr2
    toPlace toPincode toStateCode actualToStateCode totalValue cgstValue sgstValue igstValue cessValue TotNonAdvolVal OthValue mainHsnCode productName productDesc hsnCode qtyUnit quantity taxableAmount sgstRate cgstRate igstRate cessRate
    cessNonAdvol totInvValue transMode transDistance transporterName transporterId transDocNo transDocDate vehicleNo vehicleType""".split())


class More(base.Book):
    def rows(self, q, *a):
        with store.db() as c:
            return store.rows(c, q, *a)

    def worth(self):
        return books.report({"name": "worth"})["rows"][-1][1]

    def way(self, w):
        with store.db() as c:
            return books.drawer(c, w)

    def family(self, **k):
        i = store.add_person({"name": "Gupta Stores", "phone": "9833333333", "address": "Main Road 4"})["id"]
        store.save_person({"do": "details", "id": i, "name": "Gupta Stores", "phone": "9833333333", "address": "Main Road 4", **k})
        return i

    def test_rooms(self):
        rooms.save_room({"name": "Godown"})
        r = self.rows("select id from rooms")[0]["id"]
        books.buy({"name": "Amul", "room": r, "lines": [{"item": self.atta, "qty": 10, "total": 500, "expiry": day(30)}]})
        self.assertEqual(self.stock(self.atta), 15)
        books.bill({"lines": [{"item": self.atta, "qty": 6}]})
        self.assertEqual(self.rows("select room, qty from batches where item=? order by id", self.atta), [{"room": None, "qty": 0}, {"room": r, "qty": 9}], "the shop's shelf goes first, even when the store room expires earlier")
        rooms.move({"item": self.atta, "qty": 4, "from": r})
        rooms.move({"item": self.atta, "qty": 2, "from": r})
        self.assertEqual(self.rows("select qty, expiry, cost from batches where item=? and room is null and qty>0", self.atta), [{"qty": 6, "expiry": day(30), "cost": 5000}])
        with self.assertRaisesRegex(Bad, "Only 3"):
            rooms.move({"item": self.atta, "qty": 4, "from": r})
        store.save_count({"item": self.atta, "qty": 5})
        self.assertEqual(self.stock(self.atta), 8, "a count in the shop leaves the store room alone")
        store.import_sheet({"mode": "count", "text": "name\tprice\tqty\tunit\nAtta\t60\t7\t1 kg"})
        self.assertEqual(self.stock(self.atta), 10)
        with self.assertRaisesRegex(Bad, "still goods"):
            rooms.save_room({"id": r, "remove": True})

    def test_serial_numbers(self):
        mixer = store.save_item({"name": "Mixer", "price": 2500, "serial": True, "warranty": 12})["id"]
        with self.assertRaisesRegex(Bad, "1 serial numbers for 2"):
            books.buy({"name": "Bajaj", "lines": [{"item": mixer, "qty": 2, "total": 4000, "serials": "MX1"}]})
        self.assertEqual(self.rows("select * from purchases"), [], "nothing is half written")
        pid = books.buy({"name": "Bajaj", "lines": [{"item": mixer, "qty": 3, "total": 6000, "serials": "MX1\nMX2, MX3"}]})["id"]
        self.assertEqual(pen.read({"text": "mx1"})["lines"][0]["serials"], ["MX1"])
        o = books.bill({"lines": [{"item": mixer, "qty": 2, "serials": ["MX1", "MX2"]}]})
        self.assertEqual((o["lines"][0]["serials"], o["lines"][0]["until"][:4]), (["MX1", "MX2"], str(store.today().year + 1)))
        with self.assertRaisesRegex(Bad, "sold already"):
            books.bill({"lines": [{"item": mixer, "qty": 1, "serials": ["mx1"]}]})
        self.assertEqual(self.stock(mixer), 1, "the refused bill took nothing")
        self.assertEqual(pen.read({"text": "MX2"})["do"], "serial")
        line = o["lines"][0]["id"]
        with self.assertRaisesRegex(Bad, "say which"):
            books.take_back({"id": o["id"], "shelf": True, "lines": [{"id": line, "qty": 1}]})
        books.take_back({"id": o["id"], "shelf": True, "lines": [{"id": line, "qty": 1, "serials": ["MX2"]}]})
        books.take_back({"id": o["id"], "lines": [{"id": line, "qty": 1}]})
        self.assertEqual([(x["no"], x["gone"], x["ord"]) for x in self.rows("select * from serials order by no")], [("MX1", "broken", None), ("MX2", None, None), ("MX3", None, None)])
        books.send_back({"id": pid, "line": self.rows("select rowid id from plines")[0]["id"], "qty": 1, "serials": "MX3"})
        with self.assertRaisesRegex(Bad, "not in the shop"):
            books.bill({"lines": [{"item": mixer, "qty": 1, "serials": ["MX3"]}]})
        books.save_supplier({"name": "Second"})
        books.buy({"name": "Second", "lines": [{"item": mixer, "qty": 2, "total": 4000}]})
        b = books.bill({"lines": [{"item": mixer, "qty": 2, "serials": ["MX2"]}]})
        with self.assertRaisesRegex(Bad, "write it on the bill first"):
            books.take_back({"id": b["id"], "lines": [{"id": b["lines"][0]["id"], "qty": 1}]})
        books.void({"id": b["id"]})
        self.assertIsNone(self.rows("select ord from serials where no='MX2'")[0]["ord"])

    def test_cheques(self):
        k = self.family()
        store.save_person({"do": "due", "id": k, "amount": 900})
        before = self.worth()
        bank.write({"kind": "customer", "id": k, "amount": 900, "no": "000123", "bank": "SBI"})
        x = self.rows("select id from cheques")[0]["id"]
        self.assertEqual((store.person(k)["due"], self.way("bank"), self.worth()), (0, 0, before), "the paper changes hands, the money has not moved")
        with self.assertRaisesRegex(Bad, "still open"):
            store.save_person({"do": "forget", "id": k})
        bank.step({"id": x, "to": "bank"})
        bank.step({"id": x, "to": "bounced", "fee": 118, "charge": 150})
        self.assertEqual((store.person(k)["due"], self.way("bank"), self.worth()), (105000, -11800, before - 11800 + 15000))
        self.assertIn(["Charged for bounced cheques", 15000], books.report({"name": "profit"})["rows"])
        with self.assertRaisesRegex(Bad, "moved on"):
            bank.step({"id": x, "to": "cleared"})
        books.buy({"name": "Amul", "lines": [{"item": self.atta, "qty": 1, "total": 500}]})
        sup = self.rows("select id from suppliers")[0]["id"]
        before = self.worth()
        books.save_supplier({"do": "pay", "way": "cheque", "id": sup, "amount": 500, "no": "7", "day": day(3)})
        self.assertEqual((books.supplier_page(sup)["due"], self.worth()), (0, before))
        with store.db() as c:
            self.assertEqual(bank.coming(c, store.today() + timedelta(3)), [("Amul", -50000)])
        bank.step({"id": x + 1, "to": "cleared"})
        self.assertEqual((self.way("bank"), self.worth()), (-61800, before))

    def test_loans(self):
        before = self.worth()
        bank.save_loan({"name": "SBI Mudra", "amount": 200000, "rate": 12, "months": 24})
        x = bank.page({})["loans"][0]
        self.assertEqual((x["emi"], x["part"], self.way("bank"), self.worth()), (941500, 200000, 20000000, before), "a loan makes nobody richer")
        bank.save_loan({"do": "pay", "id": x["id"], "amount": 9415, "interest": 2000})
        y = bank.page({})["loans"][0]
        self.assertEqual((y["left"], self.worth()), (20000000 - 741500, before - 200000), "only the interest is gone")
        self.assertIn(["Interest on loans", -200000], books.report({"name": "profit"})["rows"])
        self.assertGreater(y["next"], x["next"])
        while y["left"]:
            bank.save_loan({"do": "pay", "id": x["id"], "amount": y["pay"] / 100, "interest": y["part"] / 100})
            y = bank.page({})["loans"][0]
        self.assertEqual(y["n"], 24, "the last instalment ends it")
        for bad in ({"amount": 5, "interest": 6}, {"amount": 5}):
            with self.assertRaises(Bad):
                bank.save_loan({"do": "pay", "id": x["id"], **bad})
        with self.assertRaisesRegex(Bad, "does not even pay"):
            bank.save_loan({"name": "X", "amount": 1000, "rate": 24, "emi": 20})

    def tax_shop(self, **k):
        store.save_settings({"name": "Maa Tara", "gst": "regular", "gstin": "19ABCDE1234F1Z5", "address": "Durgachak", **k})
        return store.save_item({"name": "Ghee", "price": 640, "gst": 5, "qty": 90, "hsn": "0405"})["id"]

    def test_files_for_the_tax_portals(self):
        ghee = self.tax_shop()
        rice = store.save_item({"name": "Rice", "price": 52, "loose": True, "qty": 500, "hsn": "1006"})["id"]
        k = self.family(gstin="20AAACG1234F1Z5", place="Ranchi")
        o = books.bill({"customer": k, "lines": [{"item": ghee, "qty": 83}, {"item": rice, "qty": 2500}], "disc": 100})
        with self.assertRaisesRegex(Bad, "your town, your PIN code, the buyer’s PIN code"):
            papers.save({"do": "einvoice", "id": o["id"]})
        store.save_settings({"place": "Haldia", "pin": "721602"})
        store.save_person({"do": "details", "id": k, "name": "Gupta Stores", "phone": "9833333333", "address": "Main Road 4", "gstin": "20AAACG1234F1Z5", "place": "Ranchi", "pin": "834001"})
        x = papers.save({"do": "einvoice", "id": o["id"]})["file"][0]
        v = x["ValDtls"]
        self.assertEqual((x["DocDtls"]["No"], x["BuyerDtls"]["Stcd"], v["CgstVal"], v["TotInvVal"]), (o["no"], "20", 0, o["due"] / 100))
        self.assertAlmostEqual(v["AssVal"] + v["IgstVal"], v["TotInvVal"], 2)
        for n in x["ItemList"]:
            self.assertAlmostEqual(n["AssAmt"] * n["GstRt"] / 100, n["IgstAmt"], delta=.02)
            self.assertAlmostEqual(n["UnitPrice"] * n["Qty"], n["TotAmt"], delta=1)
        self.assertEqual([(n["Qty"], n["Unit"]) for n in x["ItemList"]], [(83, "NOS"), (2.5, "KGS")])
        with self.assertRaisesRegex(Bad, "vehicle"):
            papers.save({"do": "eway", "id": o["id"]})
        with self.assertRaisesRegex(Bad, "distance"):
            papers.save({"do": "eway", "id": o["id"], "vehicle": "WB30A1234"})
        e = papers.save({"do": "eway", "id": o["id"], "vehicle": "wb 30 a 1234", "far": 420})["file"]["billLists"][0]
        self.assertEqual((e["vehicleNo"], e["toStateCode"], e["totInvValue"], e["itemList"][0]["igstRate"]), ("WB30A1234", 20, o["due"] / 100, 5))
        self.assertEqual(set(e) | set(e["itemList"][0]), OFFICIAL | {"itemList", "itemNo"}, "the fields of the official list 1.0.0621")
        self.assertEqual((e["itemList"][0]["hsnCode"], e["mainHsnCode"]), ("0405", "0405"), "the zero in front stays")
        self.assertEqual((papers.plain("মা তারা", 100), papers.plain("Ghosh’s (Main) Rd, 4/2", 120), papers.plain("A&B #1", 9, "")), ("", "Ghosh s Main Rd, 4/2", "A B 1"))
        with self.assertRaisesRegex(Bad, "4 or 8"), store.db() as c:
            c.execute("update lines set hsn='040500' where ord=?", (o["id"],))
            papers.save({"do": "eway", "id": o["id"], "vehicle": "WB30A1234", "far": 420})
        with self.assertRaisesRegex(Bad, "12 digits"):
            papers.save({"do": "numbers", "id": o["id"], "ewb": "123"})
        papers.save({"do": "numbers", "id": o["id"], "irn": "ab" * 32, "ewb": "1234 5678 9012", "qr": "signed"})
        with store.db() as c:
            self.assertEqual(books.whole(c, o["id"])["papers"]["ewb"], "123456789012")
        self.assertEqual(books.report({"name": "b2b"})["rows"][0][-1], "ab" * 32)
        with self.assertRaisesRegex(Bad, "portal first"):
            books.void({"id": o["id"]})
        self.assertEqual(self.stock(ghee), 7, "a refused cancel changes nothing")
        back = books.take_back({"id": o["id"], "lines": [{"id": o["lines"][0]["id"], "qty": 1}]})
        note = papers.save({"do": "einvoice", "id": back["id"]})["file"][0]
        self.assertEqual((note["DocDtls"]["Typ"], note["RefDtls"]["PrecDocDtls"][0]["InvNo"]), ("CRN", o["no"]))
        self.assertGreater(note["ValDtls"]["TotInvVal"], 0)

    def test_a_number_that_travels_with_the_goods(self):
        ghee = self.tax_shop(place="Haldia", pin="721602")
        k = self.family(place="Ranchi", pin="834001", state="20")
        o = self.order([(ghee, 80)], "9833333333", True)
        self.go(o, "accept")
        e = papers.save({"do": "eway", "id": o["id"], "vehicle": "WB30A1234", "far": 420})["file"]["billLists"][0]
        self.assertEqual((e["toGstin"], e["cgstValue"], e["igstValue"] > 0), ("URP", 0, True), "sent to another state: IGST")
        self.go(o, "out", "delivered", pay="upi")
        self.assertEqual(self.rows("select no from orders where id=?", o["id"])[0]["no"], e["docNo"], "one number, none is lost")
        self.assertEqual(store.person(k)["due"], 0)
        gst = books.report({"name": "gst"})["rows"][0]
        store.save_person({"do": "details", "id": k, "name": "Gupta Stores", "phone": "9833333333", "state": "19"})
        self.assertEqual(books.report({"name": "gst"})["rows"][0], gst, "a family that moves does not change old tax")
        store.save_person({"do": "details", "id": k, "name": "Gupta Stores", "phone": "9833333333", "address": "x", "place": "Ranchi", "pin": "834001", "state": "20"})
        e = papers.save({"do": "eway", "vehicle": "WB30A1234", "far": 420, "id": books.bill({"customer": k, "lines": [{"item": ghee, "qty": 1}]})["id"]})["file"]["billLists"][0]
        self.assertEqual((e["toStateCode"], e["actualToStateCode"], e["igstValue"]), (19, 20, 0), "sold at the counter, taken home to another state")

    def test_card(self):
        books.bill({"lines": [{"item": self.big, "qty": 1}], "card": 200})
        self.assertEqual((self.way("card"), self.way("cash")), (20000, 8000))
        books.save_money({"what": "move", "amount": 196, "way": "card", "to": "bank", "fee": 4})
        self.assertEqual((self.way("card"), self.way("bank")), (0, 19600))
        self.assertIn(["Spent: Card and online fees", -400], books.report({"name": "profit"})["rows"])
        with self.assertRaisesRegex(Bad, "more than the bill"):
            books.bill({"lines": [{"item": self.big, "qty": 1}], "card": 200, "upi": 100})

    def switch_on(self):
        outside.save({"name": "razorpay", "user": "rzp_test_1", "password": "hush"})
        outside.save({"name": "msg91", "password": "hush2", "out": "T-OUT"})
        outside.save({"name": "shiprocket", "user": "a@example.com", "password": "hush3", "pickup": "Home"})
        self.addCleanup((store.DATA / "services.json").unlink)

    def test_paid_online(self):
        self.switch_on()
        self.assertEqual((store.DATA / "services.json").stat().st_mode & 0o77, 0, "nobody else on the server reads the keys")
        self.assertNotIn("hush", json.dumps(outside.ready()))
        state, calls = {"status": "created", "amount_paid": 0, "currency": "INR"}, []

        def razorpay(name, path, body=None, headers=None):
            calls.append((path, body))
            return {"id": f"plink_{len(self.rows('select id from paylinks')) + (body is not None)}", "short_url": "https://rzp.io/i/1", **state}
        with mock.patch.object(outside, "call", razorpay):
            o = self.order([(self.atta, 2)], pay="card")
            with self.assertRaises(Bad):
                outside.pay({"token": o["token"]})
            self.go(o, "accept")
            self.assertEqual(outside.pay({"token": o["token"], "here": "https://shop.example/"})["url"], outside.pay({"token": o["token"]})["url"])
            self.assertEqual(sum(p == "/payment_links" for p, _ in calls), 1, "one link, however often they tap")
            self.assertEqual((calls[0][1]["amount"], calls[0][1]["accept_partial"]), (12000, False))
            outside.paid({"token": o["token"]})
            self.assertEqual(store.customer_order(o["token"])["paid"], 0, "coming back is not paying")
            state.update(status="paid", amount_paid=100)
            with self.assertRaises(Bad):
                outside.paid({"token": o["token"]})
            state["amount_paid"] = 12000
            for again in (outside.paid, lambda b: outside.look(), outside.paid):
                again({"token": o["token"]})
            self.assertEqual((store.customer_order(o["token"])["paid"], self.way("card")), (12000, 12000), "written once")
            self.go(o, "delivered", pay="cash")
            k = self.rows("select id from customers")[0]["id"]
            self.assertEqual((self.way("cash"), self.way("card"), store.person(k)["due"]), (0, 12000, 0))
            state.update(status="created", amount_paid=0)
            o = self.order([(self.atta, 1)], pay="card")
            self.go(o, "accept")
            both = [base.threading.Thread(target=outside.pay, args=({"token": o["token"]},)) for _ in range(4)]
            [t.start() for t in both], [t.join() for t in both]
            self.assertEqual(len(self.rows("select * from paylinks where ord=?", o["id"])), 1, "four phones, one link")
            outside.save({"name": "razorpay", "user": "rzp_new", "password": "x"})
            self.assertEqual(self.rows("select * from paylinks where state='created'"), [])
            self.go(o, "cancel")
            o = self.order([(self.atta, 1)], pay="card")
            self.go(o, "accept")
            outside.pay({"token": o["token"]})
            state.update(status="paid", amount_paid=6000)
            outside.look()
            self.go(o, "cancel")
            self.assertEqual(store.person(k)["due"], -6000, "money for a cancelled order stands in their khata")
            store.save_person({"do": "refund", "id": k, "amount": 60, "way": "card"})
            self.assertEqual((store.person(k)["due"], self.way("card")), (0, 12000))
            with self.assertRaises(Bad):
                store.save_person({"do": "refund", "id": k, "amount": 1})

    def test_sms_and_couriers(self):
        self.switch_on()
        store.save_settings({"pin": "721602"})
        calls, fail = [], []
        answers = {"/flow": {"type": "success"}, "/orders/create/adhoc": {"shipment_id": 9}, "/courier/assign/awb": {"awb_assign_status": 1, "response": {"data": {"awb_code": "AWB7", "courier_name": "Delhivery"}}},
                   "/courier/generate/pickup": {"pickup_status": 1, "response": {"pickup_scheduled_date": "tomorrow"}}, "/courier/track/awb/AWB7": {"tracking_data": {"track_status": 1, "shipment_track": [{"current_status": "In Transit"}]}}}
        asks = {"data": {"available_courier_companies": [{"courier_company_id": n, "courier_name": name, "rate": rate} for n, name, rate in ((2, "B", 90), (1, "A", 61.5), (3, "C", "N/A"))]}}

        def there(name, path, body=None, headers=None):
            calls.append((path, body))
            if path == "/auth/login":
                return {"token": "t"}
            if fail and path != "/flow":
                raise fail.pop()
            return answers.get(path, asks)
        to = {"place": "Pune", "pin": "411001", "state": "27", "weight": "1.5"}
        with mock.patch.object(outside, "call", there), mock.patch.object(outside.threading, "Thread", lambda target, args=(), daemon=True: mock.Mock(start=lambda: target(*args))):
            o = self.order([(self.atta, 2)])
            with self.assertRaisesRegex(Bad, "Accept the order first"):
                doorstep.parcel({"do": "prices", "id": o["id"], **to})
            self.go(o, "accept")
            self.assertEqual([(x["name"], x["rate"]) for x in doorstep.parcel({"do": "prices", "id": o["id"], **to})["list"]], [("A", 6150), ("B", 9000)])
            fail.append(outside.WrongKey("old token"))
            self.assertEqual(doorstep.parcel({"do": "book", "id": o["id"], "courier": 1, "rate": "61.5", **to})["awb"], "AWB7")
            sent = next(b for p, b in calls if p == "/orders/create/adhoc")
            self.assertEqual((sent["payment_method"], sent["sub_total"], sent["billing_state"]), ("COD", 120, "Maharashtra"))
            self.assertEqual((store.customer_order(o["token"])["status"], store.customer_order(o["token"])["parcel"]["awb"]), ("out", "AWB7"))
            said = [b for p, b in calls if p == "/flow"]
            self.assertEqual((len(said), said[0]["template_id"], said[0]["recipients"][0]["mobiles"], said[0]["recipients"][0]["VAR3"]), (1, "T-OUT", "919811111111", "Rs 120"))
            with self.assertRaisesRegex(Bad, "already"):
                doorstep.parcel({"do": "book", "id": o["id"], "courier": 1, **to})
            self.assertEqual(doorstep.parcel({"do": "track", "id": o["id"]})["said"], "In Transit")
        o = self.order([(self.atta, 1)], "9822222222")
        self.go(o, "accept")
        with self.assertRaisesRegex(Bad, "https"):
            doorstep.parcel({"do": "hand", "id": o["id"], "courier": "DTDC", "awb": "1", "link": "javascript:alert(1)"})
        outside.save({"name": "msg91", "remove": True})
        doorstep.parcel({"do": "hand", "id": o["id"], "courier": "DTDC", "awb": "Z1"})
        self.assertEqual(store.customer_order(o["token"])["parcel"]["courier"], "DTDC")

    def test_the_label_of_a_scale(self):
        dal = store.save_item({"name": "Moong Dal", "price": 120, "loose": True, "qty": 20, "plu": 42})["id"]

        def code(n):
            n = f"21{42:05d}{n:05d}"
            return n + str(-sum(int(x) * (3 if k % 2 else 1) for k, x in enumerate(n)) % 10)
        self.assertEqual(pen.read({"text": code(750)})["do"], "code", "off until the shop switches it on")
        store.save_settings({"scale": "weight"})
        self.assertEqual(pen.read({"text": code(750)})["lines"], [{"written": code(750), "item": dal, "qty": 750}])
        with self.assertRaisesRegex(Bad, "not read well"):
            pen.read({"text": code(750)[:-1] + str((int(code(750)[-1]) + 1) % 10)})
        store.save_settings({"scale": "price"})
        self.assertEqual(pen.read({"text": code(4500)})["lines"][0]["qty"], 375, "45 rupees of a dal at 120 a kilo")


if __name__ == "__main__":
    unittest.main()
