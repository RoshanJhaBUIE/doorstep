"""python3 -m unittest -q test_doorstep   (no AI and no push service is called)"""
import http.client
import io
import json
import os
import tempfile
import threading
import unittest
from datetime import timedelta
from unittest import mock

os.environ["DOORSTEP_DATA"] = tempfile.mkdtemp(prefix="doorstep-test-")
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("DOORSTEP_AI", None)
import ai  # noqa: E402
import books  # noqa: E402
import doorstep  # noqa: E402
import home  # noqa: E402
import pen  # noqa: E402
import push  # noqa: E402
import store  # noqa: E402
from store import Bad  # noqa: E402


def day(n):
    return str(store.today() + timedelta(n))


class Book(unittest.TestCase):
    def setUp(self):
        (store.DATA / "shop.db").unlink(missing_ok=True)
        store.setup()
        self.atta = store.save_item({"name": "Atta", "unit": "1 kg", "price": "60", "qty": 5, "expiry": day(100), "aliases": "আটা"})["id"]
        self.big = store.save_item({"name": "Atta", "unit": "5 kg", "price": "280", "qty": 3, "aliases": "আটা"})["id"]
        self.ors = store.save_item({"name": "ORS Sachet", "price": 22, "qty": 10, "expiry": day(40), "med": True})["id"]
        self.n = 0

    def order(self, items, who="9811111111", shop=False, **k):
        self.n += 1
        return store.place({"name": "Asha", "phone": who, "address": "C-14", "kind": "home", "items": [{"key": str(a), "qty": b} for a, b in items], **k}, shop)

    def go(self, o, *steps, **k):
        for do in steps:
            out = store.change_order({"id": o["id"], "do": do, **k})
        return out

    def stock(self, item):
        with store.db() as c:
            return store.on_shelf(c, item)


class Shop(Book):
    def test_oldest_goes_first_and_comes_back(self):
        store.save_batch({"item": self.atta, "qty": 2, "expiry": day(5)})
        store.save_batch({"item": self.atta, "qty": 9, "expiry": day(-1)})
        self.assertEqual(self.stock(self.atta), 7, "expired stock is never for sale")
        o = self.order([(self.atta, 3)])
        self.go(o, "accept")
        with store.db() as c:
            self.assertEqual([(p["qty"], p["expiry"]) for p in store.rows(c, "select * from picks")], [(2, day(5)), (1, day(100))])
        self.go(o, "cancel")
        self.assertEqual(self.stock(self.atta), 7)
        with self.assertRaises(Bad):
            self.go(o, "delivered")

    def test_two_people_want_the_last_one(self):
        a, b = self.order([(self.atta, 4)]), self.order([(self.atta, 4)], "9822222222")
        self.go(a, "accept")
        with self.assertRaisesRegex(Bad, "Only 1 of Atta"):
            self.go(b, "accept")
        self.assertEqual(self.stock(self.atta), 1, "a refused order takes nothing")
        with store.db() as c:
            line = store.one(c, "select id from lines where ord=?", b["id"])["id"]
        self.assertEqual(self.go(b, "accept", lines=[{"id": line, "qty": 1}])["status"], "accepted", "less of the same needs no question")

    def test_prices_and_repeats(self):
        with self.assertRaisesRegex(Bad, "price has changed"):
            self.order([(self.atta, 1)], goods=5000)
        store.save_settings({"fee": 20, "free_over": 200, "min": 50})
        a = self.order([(self.atta, 1)], key="same", goods=6000)
        self.assertEqual(a["total"], 8000)
        self.assertEqual(self.order([(self.atta, 1)], key="same")["token"], a["token"], "the same tap twice is one order")
        self.assertEqual(self.order([(self.big, 1)])["total"], 28000)
        with self.assertRaisesRegex(Bad, "starts at"):
            self.order([(self.ors, 1)])

    def test_the_shop_asks_before_it_swaps(self):
        o = self.order([(self.atta, 1)], notes=["posto 100g", "kesar"])
        with self.assertRaisesRegex(Bad, "First say what"):
            self.go(o, "accept")
        with store.db() as c:
            ls = store.rows(c, "select * from lines where ord=?", o["id"])
        lines = [{"id": ls[0]["id"], "qty": 1}, {"id": ls[1]["id"], "qty": 2, "item": self.ors}, {"id": ls[2]["id"], "qty": 0}]
        self.assertEqual(self.go(o, "accept", lines=lines)["status"], "asking")
        self.assertEqual(self.stock(self.ors), 10)
        seen = store.customer_order(o["token"])
        self.assertEqual(seen["goods"], 6000 + 4400)
        self.assertEqual(seen["lines"][1]["was"], "posto 100g")
        store.customer_answer({"token": o["token"], "do": "without"})
        seen = store.customer_order(o["token"])
        self.assertEqual((seen["status"], seen["goods"], len(seen["lines"])), ("accepted", 6000, 1))
        with store.db() as c:
            self.assertIn("posto", store.one(c, "select aliases from items where id=?", self.ors)["aliases"], "the list learns the word")
        with self.assertRaises(Bad):
            store.customer_answer({"token": o["token"], "do": "cancel"})

    def test_sold_out_while_asking(self):
        o = self.order([], notes=["ors"])
        with store.db() as c:
            line = store.one(c, "select id from lines where ord=?", o["id"])["id"]
        self.go(o, "accept", lines=[{"id": line, "qty": 8, "item": self.ors}])
        self.go(self.order([(self.ors, 9)], "9822222222"), "accept")
        with self.assertRaisesRegex(Bad, "just been sold"):
            store.customer_answer({"token": o["token"], "do": "yes"})
        self.assertEqual(store.customer_order(o["token"])["status"], "new")
        self.assertEqual(self.stock(self.ors), 1)

    def test_referral_pays_once_per_new_family_and_never_yourself(self):
        store.save_settings({"ref_pct": 5, "ref_orders": 2})
        old = self.order([(self.atta, 1)], "9833333333")
        self.go(old, "accept", "delivered")
        page = store.join({"name": "Ravi", "phone": "+91 98444 44444"})["token"]
        with self.assertRaisesRegex(Bad, "don't know"):
            self.order([(self.atta, 1)], code="RAVI")
        with store.db() as c:
            rid = store.one(c, "select id from affiliates")["id"]
        store.save_affiliate({"do": "status", "id": rid, "on": True})
        for who in ("9833333333", "9844444444"):
            self.go(self.order([(self.ors, 1)], who, code="ravi"), "accept", "delivered")
        self.assertEqual(store.affiliate_page(page)["earned"], 0, "a known family and the referrer's own number earn nothing")
        first = self.order([(self.big, 1)], code="ravi")
        self.go(first, "accept")
        self.assertEqual(store.affiliate_page(page)["earned"], 0, "nothing before it is delivered")
        self.go(first, "delivered")
        for _ in range(2):
            self.go(self.order([(self.ors, 1)]), "accept", "delivered")
        a = store.affiliate_page(page)
        self.assertEqual((a["people"], a["orders"], a["earned"]), (1, 2, 1400 + 110))
        with self.assertRaisesRegex(Bad, "You owe"):
            store.save_affiliate({"do": "pay", "id": rid, "amount": 100})
        store.save_affiliate({"do": "pay", "id": rid, "amount": "15.10"})
        self.assertEqual(store.affiliate_page(page)["paid"], 1510)

    def test_khata_is_private_and_by_permission(self):
        with self.assertRaisesRegex(Bad, "khata"):
            self.order([(self.atta, 1)], pay="khata")
        o = self.order([(self.atta, 1)])
        me = o["me"]
        store.join({"name": "Asha", "phone": "9811111111"})
        with store.db() as c:
            self.assertIsNone(store.shop_front(c, me)["me"]["affiliate"], "nobody has shown yet that this number is theirs")
        stranger = self.order([(self.atta, 1)], name="Thief", address="Elsewhere")
        self.assertIsNone(stranger["me"], "knowing a number does not open the family's page")
        with store.db() as c:
            k = store.one(c, "select * from customers")
        self.assertEqual((k["name"], k["address"]), ("Asha", "C-14"))
        with store.db() as c:
            self.assertEqual(len(store.shop_front(c, me)["me"]["orders"]), 1, "an order from an unknown phone is not shown on the page")
        self.assertTrue(store.person(k["id"])["stranger"])
        store.save_person({"do": "newlink", "id": k["id"]})
        with store.db() as c:
            self.assertIsNone(store.shop_front(c, me)["me"], "the old link is dead")
        me = store.person(k["id"])["token"]
        self.assertEqual(len(store.person(k["id"])["orders"]), 2)
        store.save_person({"do": "credit", "id": k["id"], "on": True})
        with self.assertRaisesRegex(Bad, "khata"):
            self.order([(self.atta, 1)], pay="khata")
        self.go(self.order([(self.atta, 1)], pay="khata", me=me), "accept", "delivered")
        store.save_person({"do": "paid", "id": k["id"], "amount": 20})
        with store.db() as c:
            self.assertEqual(store.shop_front(c, me)["me"]["due"], 4000)

    def test_rounds_fill_up(self):
        t = store.now() + timedelta(minutes=5)
        store.save_round({"area": "Late", "time": t.strftime("%H:%M"), "days": "0123456", "places": 1})
        with store.db() as c:
            slots = store.upcoming(c)
        self.assertNotIn(day(0) if t.date() == store.today() else None, [s["day"] for s in slots], "too late for the one that leaves in 5 minutes")
        with self.assertRaisesRegex(Bad, "Pick a delivery round"):
            self.order([(self.atta, 1)])
        slot = {"round": slots[0]["id"], "day": slots[0]["day"]}
        self.order([(self.atta, 1)], **slot)
        with self.assertRaisesRegex(Bad, "full"):
            self.order([(self.atta, 1)], "9822222222", **slot)

    def test_dates_as_printed(self):
        self.assertEqual(store.expiry("02/2028"), "2028-02-29")
        self.assertEqual(store.expiry("31.5.27"), "2027-05-31")
        self.assertEqual(store.expiry("MAY 27"), "2027-05-31")
        self.assertEqual(store.expiry("30-May-27"), "2027-05-30", "as Excel writes it")
        self.assertEqual(store.phone("+91 98444 44444"), store.phone("098444 44444"))
        with self.assertRaises(Bad):
            store.phone("98444444441")
        self.assertEqual(store.expiry("০৫/২০২৭"), "2027-05-31")
        self.assertIsNone(store.expiry(""))
        for wrong in ("31/02/2027", "13/2027", "soon", "xyz 2027"):
            with self.assertRaises(Bad):
                store.expiry(wrong)

    def test_each_warning_comes_once(self):
        with store.db() as c:
            self.assertEqual([b["name"] for b in store.newly_expiring(c)], ["ORS Sachet"])
            self.assertEqual(store.newly_expiring(c), [])
            c.execute("update batches set expiry=? where item=?", (day(29), self.ors))
            self.assertEqual(len(store.newly_expiring(c)), 1)
        milk = store.save_item({"name": "Milk", "price": 30, "qty": 5, "expiry": day(4), "fresh": True})["id"]
        with store.db() as c:
            self.assertNotIn("Milk", [b["name"] for b in store.expiring(c)])
            c.execute("update batches set expiry=? where item=?", (day(1), milk))
            self.assertEqual([b["name"] for b in store.newly_expiring(c)], ["Milk"])

    def test_sheet_from_other_software(self):
        sheet = "Code,Item Name,Pack,MRP,Closing Stock,Expiry\n1,Atta,1 kg,62.00,3,05/2028\n2,\"Rice, Miniket\",5 kg,\"1,340\",8,\n"
        self.assertEqual({k: v for k, v in store.import_sheet({"text": sheet, "mode": "count", "look": True}).items() if k != "pieces"}, {"new": 1, "known": 1, "missing": 2})
        self.assertEqual(self.stock(self.atta), 5, "looking changes nothing")
        store.import_sheet({"text": sheet, "mode": "count"})
        self.assertEqual(self.stock(self.atta), 3)
        with store.db() as c:
            self.assertEqual(store.one(c, "select qty from sold where item=?", self.atta)["qty"], 2, "what went missing was sold at the counter")
            self.assertEqual(store.one(c, "select price from items where name='Rice, Miniket'")["price"], 134000)
        store.import_sheet({"text": "Atta\t62\t10\t2028-06-30\t\t1 kg", "mode": "add"})
        self.assertEqual(self.stock(self.atta), 13)
        with self.assertRaisesRegex(Bad, "Row 2: Write the price"):
            store.import_sheet({"text": "Atta\t62\t1\nTea\tlots\t1"})

    def test_a_list_in_three_scripts(self):
        store.save_item({"name": "Maggi Noodles", "unit": "280 g", "price": 58, "qty": 9})
        store.save_item({"name": "Marie Gold", "unit": "250 g", "price": 40, "qty": 9})
        store.save_item({"name": "Sugar", "unit": "1 kg", "price": 48, "qty": 9, "aliases": "চিনি, chini"})
        got = [(x["key"], x["qty"]) for x in doorstep.read({"text": "আটা ৫ কেজি\n2 kg atta\nmagi 4\nচিনি 500 গ্রাম\nchini 2 kg\natta\n3 packets marie gold\nsaffron"})["lines"]]
        ids = {(r["name"], r["unit"]): str(r["item"]) for r in store.back_office()["items"] for r in [{**r, "item": r["id"]}]}
        self.assertEqual(got, [(str(self.big), 1), (str(self.atta), 2), (ids["Maggi Noodles", "280 g"], 4), (None, 1), (ids["Sugar", "1 kg"], 2), (None, 1), (ids["Marie Gold", "250 g"], 3), (None, 1)])

    def test_use_soon_shelf_sells_only_that_batch(self):
        store.save_batch({"item": self.atta, "qty": 2, "expiry": day(6), "price": 40})
        self.assertEqual(self.stock(self.atta), 5)
        with store.db() as c:
            key = next(x["key"] for x in store.catalogue(c) if "expiry" in x)
        o = self.order([(key, 2)])
        self.assertEqual(o["total"], 8000)
        self.go(o, "accept")
        self.assertEqual(self.stock(self.atta), 5)
        with self.assertRaisesRegex(Bad, "sold out"):
            self.order([(key, 1)])

    def test_who_to_look_after(self):
        ids = []
        for ago in (62, 42, 21):
            o = self.order([(self.ors, 1)], remind=True)
            self.go(o, "accept", "delivered")
            ids.append((store.now().timestamp() - ago * 86400, o["id"]))
        with store.db() as c:
            c.executemany("update orders set created=? where id=?", ids)
            self.assertEqual([x["kind"] for x in store.look_after(c)], ["low"])
            c.execute("update meds set expiry=?", (day(20),))
            self.assertEqual([x["kind"] for x in store.look_after(c)], ["med"])
            c.execute("update customers set remind=0")
            self.assertEqual(store.look_after(c), [], "no reminder without a yes")

    def test_push_can_be_read_by_the_phone_only(self):
        if not push.READY:
            self.skipTest("cryptography is not installed")
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        phone_key, auth = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
        mine = push.point(phone_key.public_key())
        sealed = push.seal(b"hello", push.b64(mine), push.b64(auth))
        salt, ours, body = sealed[:16], sealed[21:86], sealed[86:]
        shared = phone_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ours))
        ikm = push.derive(shared, auth, b"WebPush: info\0" + mine + ours, 32)
        plain = AESGCM(push.derive(ikm, salt, b"Content-Encoding: aes128gcm\0", 16)).decrypt(push.derive(ikm, salt, b"Content-Encoding: nonce\0", 12), body, None)
        self.assertEqual(plain, b"hello\x02")
        good = {"p256dh": push.b64(mine), "auth": push.b64(auth)}
        push.subscribe({"endpoint": "https://fcm.googleapis.com/x", **good})
        for bad in ("http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://fcm.googleapis.com.evil.example/x", "https://a@evil.example/x"):
            with self.assertRaises(Bad):
                push.subscribe({"endpoint": bad, **good})

    def money(self, way="cash"):
        with store.db() as c:
            return books.drawer(c, way)

    def family(self, name="Asha", who="9811111111", **k):
        return store.add_person({"name": name, "phone": who, **k})["id"]

    def test_a_bill_moves_stock_money_and_khata(self):
        k = self.family(due="50")
        b = books.bill({"customer": k, "lines": [{"item": self.atta, "qty": 2}, {"item": self.big, "qty": 1}, {"name": "Carry bag", "price": "5.40", "qty": 1}], "upi": "100", "khata": "200", "disc": "10", "key": "one"})
        self.assertEqual((b["goods"], b["due"], b["disc"]), (12000 + 28000 + 540, 39500, 1040), "a bill is in whole rupees")
        self.assertEqual(books.bill({"key": "one", "lines": []})["id"], b["id"], "sent twice over a bad line is one bill")
        self.assertEqual((self.money(), self.money("upi"), self.stock(self.atta)), (9500, 10000, 3))
        with store.db() as c:
            self.assertEqual(store.balance(c, k), 25000)
        books.void({"id": b["id"]})
        self.assertEqual((self.money(), self.money("upi"), self.stock(self.atta)), (0, 0, 5))
        with store.db() as c:
            self.assertEqual(store.balance(c, k), 5000)
        self.assertEqual(books.bill({"lines": [{"item": self.atta, "qty": 1}]})["no"].split("/")[1], "2", "the number of a cancelled bill is never used again")

    def test_a_bill_that_must_not_be(self):
        k = self.family()
        for wrong, why in (({"lines": []}, "empty"), ({"lines": [{"item": self.atta, "qty": 1}], "khata": 60}, "whose khata"), ({"lines": [{"item": self.atta, "qty": 1}], "upi": 61}, "more than"), ({"lines": [{"item": self.atta, "qty": 1}], "disc": 61}, "discount is more")):
            with self.assertRaisesRegex(Bad, why):
                books.bill(wrong)
        store.save_person({"do": "details", "id": k, "name": "Asha", "phone": "9811111111", "cap": 50})
        with self.assertRaisesRegex(Bad, "over the limit"):
            books.bill({"customer": k, "lines": [{"item": self.atta, "qty": 1}], "khata": 60})
        self.assertEqual((self.stock(self.atta), self.money()), (5, 0), "a refused bill changes nothing")
        store.save_item({"id": self.atta, "name": "Atta", "unit": "1 kg", "price": 60, "mrp": 62})
        with self.assertRaisesRegex(Bad, "MRP"):
            books.bill({"lines": [{"item": self.atta, "qty": 1, "price": 63}]})

    def test_the_book_may_be_wrong_but_the_customer_leaves_with_the_goods(self):
        books.bill({"lines": [{"item": self.big, "qty": 4}]})
        self.assertEqual(self.stock(self.big), 0)
        with store.db() as c:
            self.assertEqual(store.one(c, "select qty from sold where item=?", self.big)["qty"], 4)
            self.assertIn(self.big, [x["id"] for x in store.to_count(c)], "and the shop is asked to count it")

    def test_goods_that_come_back(self):
        k = self.family()
        books.bill({"lines": [{"item": self.atta, "qty": 1}]})
        b = books.bill({"customer": k, "lines": [{"item": self.atta, "qty": 3}], "khata": 180})
        line = b["lines"][0]["id"]
        r = books.take_back({"id": b["id"], "lines": [{"id": line, "qty": 1}], "way": "khata", "shelf": True})
        self.assertEqual((r["due"], r["title"], self.stock(self.atta)), (-6000, "Credit note", 2))
        with store.db() as c:
            self.assertEqual(store.balance(c, k), 12000)
        books.take_back({"id": b["id"], "lines": [{"id": line, "qty": 2}], "way": "cash"})
        self.assertEqual((self.stock(self.atta), self.money()), (2, 6000 - 12000), "broken goods do not go back on the shelf")
        with self.assertRaisesRegex(Bad, "only 0"):
            books.take_back({"id": b["id"], "lines": [{"id": line, "qty": 1}]})

    def test_loose_goods(self):
        rice = store.save_item({"name": "Loose Rice", "unit": "kg", "price": "52.50", "loose": True, "qty": "10"})["id"]
        b = books.bill({"lines": [{"item": rice, "qty": 750}]})
        self.assertEqual((b["goods"], b["due"], self.stock(rice)), (3938, 3900, 9250))
        self.assertEqual(self.order([(rice, 2500)])["total"], 13125)
        got = doorstep.read({"text": "loose rice 1.5 kg"})["lines"][0]
        self.assertEqual((got["key"], got["qty"]), (str(rice), 1500))

    def test_buying_sets_cost_and_what_is_owed(self):
        out = books.buy({"name": "Haldia Traders", "no": "77", "lines": [{"item": self.atta, "qty": 10, "total": "500", "expiry": "06/2028"}, {"new": "Poha", "unit": "500 g", "price": 40, "qty": 5, "total": 150}], "paid": 200})
        with self.assertRaisesRegex(Bad, "already"):
            books.buy({"name": "haldia traders", "no": "77", "lines": [{"item": self.atta, "qty": 1, "total": 50}]})
        p = books.supplier_page(out["supplier"])
        self.assertEqual((p["due"], self.stock(self.atta), self.money()), (45000, 15, -20000))
        books.send_back({"id": out["id"], "line": p["purchases"][0]["lines"][0]["id"], "qty": 4})
        self.assertEqual((books.supplier_page(out["supplier"])["due"], self.stock(self.atta)), (25000, 11))
        books.save_supplier({"do": "pay", "id": out["supplier"], "amount": 250, "way": "bank"})
        self.assertEqual((books.supplier_page(out["supplier"])["due"], self.money("bank")), (0, -25000))
        with store.db() as c:
            c.execute("update batches set qty=0 where item=? and cost is null", (self.atta,))
        books.bill({"lines": [{"item": self.atta, "qty": 2}]})
        rows = {r[0]: r[1] for r in books.report({"name": "profit"})["rows"]}
        self.assertEqual((rows["Sold, without GST"], rows["What those goods cost you"], rows["Left for you"]), (12000, -10000, 2000))

    def test_gst_inside_the_price(self):
        store.save_settings({"gst": "regular", "gstin": "19ABCDE1234F1Z5"})
        store.save_item({"id": self.atta, "name": "Atta", "unit": "1 kg", "price": 105, "gst": 5, "hsn": "1101"})
        soap = store.save_item({"name": "Detergent", "price": 118, "qty": 5, "gst": 18, "hsn": "3402"})["id"]
        b = books.bill({"lines": [{"item": self.atta, "qty": 1}, {"item": soap, "qty": 1}]})
        self.assertEqual(b["title"], "Tax invoice")
        self.assertEqual([(t["rate"], t["value"], t["cgst"], t["sgst"], t["igst"]) for t in b["tax"]], [(5, 10000, 250, 250, 0), (18, 10000, 900, 900, 0)])
        k = self.family("Odisha Stores", "9822222222")
        store.save_person({"do": "details", "id": k, "name": "Odisha Stores", "phone": "9822222222", "gstin": "21ABCDE1234F1Z5"})
        self.assertEqual(books.bill({"customer": k, "lines": [{"item": soap, "qty": 1}]})["tax"][0]["igst"], 1800, "another state: one tax")
        b = books.bill({"lines": [{"item": self.atta, "qty": 1}, {"item": soap, "qty": 1}], "disc": 23})
        self.assertEqual(sum(t["value"] + t["tax"] for t in b["tax"]), b["due"], "with a discount the parts still add up")
        self.assertEqual(len(books.report({"name": "b2b"})["rows"]), 1)
        store.save_settings({"gst": "composition"})
        b = books.bill({"lines": [{"item": soap, "qty": 1}]})
        self.assertEqual((b["title"], b["tax"][0]["tax"]), ("Bill of supply", 0))
        with self.assertRaisesRegex(Bad, "GSTIN has 15"):
            store.save_settings({"gstin": "19ABC"})

    def test_coupon_and_points(self):
        store.save_coupon({"code": "puja10", "pct": 10, "min": 100, "most": 2})
        store.save_settings({"points_pct": 2})
        with self.assertRaisesRegex(Bad, "from ₹100"):
            self.order([(self.atta, 1)], code="PUJA10")
        o = self.order([(self.big, 1)], code="puja10")
        with store.db() as c:
            self.assertEqual(store.one(c, "select goods+fee-disc n from orders")["n"], 25200)
        self.go(o, "accept", "delivered", pay="cash")
        self.assertEqual(self.money(), 25200)
        with self.assertRaisesRegex(Bad, "used the code"):
            self.order([(self.big, 1)], code="puja10")
        with store.db() as c:
            self.assertEqual(store.points_of(c, 1), 504)
        o = self.order([(self.atta, 1)], points=True, me=o["me"])
        with store.db() as c:
            self.assertEqual((store.points_of(c, 1), store.one(c, "select disc from orders where id=?", o["id"])["disc"]), (0, 504))
        self.go(o, "reject")
        with store.db() as c:
            self.assertEqual(store.points_of(c, 1), 504, "a cancelled order gives the points back")

    def test_para_price(self):
        store.save_pool({"item": self.atta, "price": 50, "need": 4, "last": day(3)})
        paid = self.order([(self.atta, 2)])
        self.go(paid, "accept", "delivered", pay="cash")
        still = self.order([(self.atta, 1)], "9822222222")
        self.go(still, "accept")
        last = self.order([(self.atta, 1)], "9833333333")
        self.assertEqual(store.settle_pools(), [], "an order counts when the shop has accepted it")
        self.go(last, "accept")
        self.assertEqual({x[0] for x in store.settle_pools()}, {1, 2, 3}, "everyone who bought hears of it")
        self.assertEqual(store.settle_pools(), [], "once")
        with store.db() as c:
            self.assertEqual(store.balance(c, 1), -2000, "who paid the old price gets the difference")
            self.assertEqual(store.one(c, "select goods from orders where id=?", still["id"])["goods"], 5000)
            self.assertEqual(store.one(c, "select price from items where id=?", self.atta)["price"], 5000)
            c.execute("update pools set last=?", (day(-1),))
        store.settle_pools()
        with store.db() as c:
            self.assertEqual(store.one(c, "select price from items where id=?", self.atta)["price"], 6000, "the normal price is back")

    def test_the_family(self):
        me = self.order([(self.atta, 1)])["me"]
        home.fridge({"me": me, "lines": [{"id": "phone-a-1", "w": "atta", "key": str(self.atta), "qty": 2}]})
        got = home.fridge({"me": me, "lines": [{"id": "phone-b-1", "w": "dudh", "qty": 1}, {"id": "phone-a-1", "gone": 1}]})["lines"]
        self.assertEqual([x["w"] for x in got], ["dudh"], "two phones, one list")
        t = (store.today() + timedelta(1)).weekday()
        home.standing({"me": me, "do": "add", "item": self.ors, "qty": 2, "days": str(t)})
        self.assertEqual(len(home.make_standing()), 1)
        self.assertEqual(home.make_standing(), [], "written down once")
        home.standing({"me": me, "do": "away", "until": day(4)})
        with store.db() as c:
            c.execute("update standing set made=?", (day(-9),))
        self.assertEqual(home.make_standing(), [], "nothing comes while they are away")
        gone = store.save_item({"name": "Posto", "price": 200})["id"]
        home.wait({"me": me, "item": gone, "on": True})
        self.assertEqual(home.came_back(), [])
        store.save_batch({"item": gone, "qty": 3})
        self.assertEqual([x[1] for x in home.came_back()], ["Posto"])
        self.assertEqual(home.came_back(), [])
        with self.assertRaises(Bad):
            home.fridge({"me": "guess"})

    def test_what_they_thought_of_it(self):
        o = self.order([(self.atta, 1)])
        with self.assertRaises(Bad):
            home.verdict({"token": o["token"], "stars": 5})
        self.go(o, "accept", "delivered")
        home.verdict({"token": o["token"], "stars": 9, "said": "good"})
        self.assertEqual(store.customer_order(o["token"])["stars"], 5)
        home.verdict({"token": o["token"], "trouble": "The packet was open"})
        self.assertTrue(any(x["trouble"] for x in store.back_office()["orders"]))

    def test_closing_the_day_and_counting(self):
        books.save_money({"what": "put", "amount": 500})
        books.save_money({"what": "spent", "who": "Electricity", "amount": 120})
        books.save_money({"what": "move", "way": "cash", "to": "bank", "amount": 100})
        self.assertEqual(books.count_cash({"amount": 275}), {"book": 28000, "real": 27500, "gap": -500})
        self.assertEqual((self.money(), self.money("bank")), (27500, 10000))
        d = books.day_page(str(store.today()))
        self.assertEqual((d["closed"]["gap"], len(d["money"])), (-500, 4))
        self.assertEqual(store.save_count({"item": self.atta, "qty": 3})["gap"], 2)
        self.assertEqual(self.stock(self.atta), 3)
        store.save_count({"item": self.atta, "qty": 6})
        self.assertEqual(self.stock(self.atta), 6)
        self.assertEqual(len(books.report({"name": "losses"})["rows"]), 2)

    def test_every_report_opens(self):
        k = self.family()
        books.bill({"customer": k, "lines": [{"item": self.atta, "qty": 1}], "khata": 60})
        for name in books.REPORTS:
            r = books.report({"name": name})
            self.assertTrue(all(len(x) == len(r["cols"]) for x in r["rows"]), name)
        self.assertEqual(books.report({"name": "dues"})["rows"][0][2], 6000)
        self.assertGreater(len(books.export()), 500)
        self.assertEqual(books.safe("=1+1"), "'=1+1")

    def test_the_pen(self):
        self.family("Mousumi Maity")
        self.family("Arup Jana", "9822222222")
        self.family("Arup Das", "9833333333")
        books.save_supplier({"name": "Amul Agency"})
        w = lambda line, role="owner": pen.read({"text": line}, role)  # noqa: E731
        x = w("2 atta 1 kg, 3 ors, mousumi khata")
        self.assertEqual((x["do"], [(i["item"], i["qty"]) for i in x["lines"]], x["way"], x["people"][0]["name"]), ("bill", [(self.atta, 2), (self.ors, 3)], "khata", "Mousumi Maity"))
        for line in ("mousumi paid 200 upi", "Mousumi ne 200 diye", "200 joma mousumi maity"):
            x = w(line)
            self.assertEqual((x["do"], x["amount"], x["people"][0]["name"]), ("paid", "200", "Mousumi Maity"), line)
        self.assertEqual(len(w("arup paid 50")["people"]), 2, "two Arups: a question, not a guess")
        self.assertEqual([p["name"] for p in w("arup das baki 150")["people"]], ["Arup Das"])
        self.assertEqual({k: v for k, v in w("electricity 840").items() if k != "note"}, {"do": "spent", "who": "Electricity", "amount": "840", "way": "cash"})
        self.assertEqual((w("amul 1200 diya")["do"], w("amul 1200 diya")["supplier"]["name"]), ("supplier", "Amul Agency"))
        self.assertEqual((w("ors price 25")["do"], w("ors price 25")["amount"]), ("price", "25"))
        x = w("came 120 ors at 15")
        self.assertEqual((x["do"], x["item"], x["qty"], x["cost"]), ("came", self.ors, 120, "15"))
        self.assertEqual(w("do atta 5 kg")["lines"][0], {"written": "do atta 5 kg", "item": self.big, "qty": 2})
        x = w("how much did I sell last week?")
        self.assertEqual((x["do"], x["name"]), ("ask", "days"))
        self.assertEqual(w("who owes me?")["name"], "dues")
        self.assertEqual(w("how much profit yesterday?")["first"], day(-1))
        self.assertNotEqual(w("ors price 25", "counter")["do"], "price", "the counter cannot change a price")
        self.assertEqual(w("who owes me?", "counter")["do"], "unknown")
        self.assertEqual(w("blah blah")["do"], "unknown")

    def test_an_old_shop_opens(self):
        import sqlite3
        (store.DATA / "shop.db").unlink()
        con = sqlite3.connect(store.DATA / "shop.db")
        con.executescript("""create table items(id integer primary key, name text not null, unit text default '', grp text default '', price int not null, aliases text default '[]', fresh int default 0, med int default 0, active int default 1);
            create table orders(id integer primary key autoincrement, token text unique, key text unique, customer int, status text, kind text, pay text, name text, phone text, address text, note text default '', round int, day text, fee int default 0, goods int default 0, affiliate int, commission int default 0, known int default 1, created real, changed real);
            insert into items(name, price) values('Atta', 6000); insert into orders(status, kind, goods, created, changed) values('delivered', 'home', 6000, 1, 2);""")
        con.commit()
        con.close()
        store.setup()
        store.setup()
        with store.db() as c:
            self.assertEqual((store.one(c, "select done from orders")["done"], store.one(c, "select cost from items")["cost"]), (2, 0))

    def test_what_the_ai_read(self):
        store.save_item({"name": "Fortune Mustard Oil", "unit": "1 L", "price": 185, "qty": 9, "aliases": "sorsher tel"})
        items = store.back_office()["items"]
        oil = next(i["id"] for i in items if "Oil" in i["name"])
        with store.db() as c:
            cat = store.catalogue(c)
        self.assertEqual(store.match_read("সরষের তেল ২ লি", ["mustard oil", "sorsher tel"], "2 l", cat)[1], 2)
        self.assertEqual(store.match_read("সরষের তেল ২ লি", ["mustard oil"], "2 l", cat)[0]["item"], oil)
        self.assertIsNone(store.match_read("posto", ["poppy seeds"], "100 g", cat)[0])
        calls = []

        def fake(model, prompt, schema, jpeg=None):
            calls.append(model)
            return {"lines": [{"written": "atta", "names": ["atta"], "amount": "5 kg", "crossed": False, "sure": model == ai.STRONG}, {"written": "soap", "names": ["soap"], "amount": "", "crossed": True, "sure": True}]}
        with mock.patch.object(ai, "ask", fake):
            self.assertEqual([(x["written"], x["sure"]) for x in ai.read_list("", "x")], [("atta", True)], "what is crossed out is not wanted")
            self.assertEqual(calls, [ai.SMALL, ai.STRONG], "a photo the small model was not sure of is read again")
            ai.read_list("", "x", lambda x: True)
            self.assertEqual(calls.pop(), ai.SMALL, "unless the shop knows the line")
            ai.read_list("atta")
            self.assertEqual(calls[2:], [ai.SMALL])
        bill = {"supplier": "X", "gstin": "", "no": "1", "day": "", "total": 100, "lines": [{"written": "atta", "names": ["atta"], "size": "1 kg", "qty": 2, "amount": 90, "mrp": 0, "gst": 5, "hsn": "", "expiry": ""}]}
        with mock.patch.object(ai, "ask", lambda *a: bill):
            self.assertFalse(ai.read_bill("x")["adds_up"])

    def test_a_return_gives_back_what_was_paid(self):
        """In pieces or at once, with points, commission and a para price: never more than the family paid."""
        toffee = store.save_item({"name": "Toffee", "unit": "1", "price": "0.50", "qty": 20, "expiry": day(9)})["id"]
        b = books.bill({"key": "t", "lines": [{"item": toffee, "qty": 10}]})
        line = b["lines"][0]["id"]
        back = [books.take_back({"id": b["id"], "lines": [{"id": line, "qty": 1}], "shelf": True})["due"] for _ in range(10)]
        self.assertEqual(-sum(back), b["due"])
        with store.db() as c:
            self.assertEqual(store.one(c, "select count(*) n from batches where item=? and expiry is null", toffee)["n"], 0, "what comes back keeps its date")
        b = books.bill({"key": "u", "lines": [{"item": self.atta, "qty": 2}]})
        with self.assertRaisesRegex(Bad, "only 2"):
            books.take_back({"id": b["id"], "lines": [{"id": b["lines"][0]["id"], "qty": 2}] * 2})

        store.save_settings({"points_pct": 10})
        store.save_pool({"item": self.big, "price": 200, "need": 2, "last": day(3)})
        b = books.bill({"key": "v", "name": "Asha", "phone": "9811111111", "lines": [{"item": self.big, "qty": 2}]})
        store.settle_pools()
        r = books.take_back({"id": b["id"], "lines": [{"id": b["lines"][0]["id"], "qty": 2}], "way": "khata"})
        with store.db() as c:
            self.assertEqual((r["due"], store.balance(c, b["customer"]), store.points_of(c, b["customer"])), (-40000, -56000, 0), "paid 560, got 160 for the para price and 400 now")

    def test_nobody_gets_in_by_a_key_or_a_number(self):
        mine = self.order([(self.atta, 1)], key="k1")
        self.assertTrue(self.order([(self.atta, 1)], key="k1")["me"], "a new family that sends twice gets its page")
        self.order([(self.atta, 1)], key="k2")
        self.assertIsNone(self.order([(self.atta, 1)], key="k2")["me"], "a stranger with the phone number does not")
        for bad in ("1e1000000", "1" * 30, "nan"):
            with self.assertRaises(Bad):
                store.number(bad)
        self.go(mine, "accept")
        with self.assertRaisesRegex(Bad, "not opened a khata"):
            self.go(mine, "delivered", pay="khata")

    def test_points_burn_only_what_is_used(self):
        store.save_settings({"points_pct": 30})
        o = self.order([(self.big, 1)])
        self.go(o, "accept", "delivered", pay="cash")
        store.save_coupon({"code": "TEN", "off": 10})
        x = self.order([(self.atta, 2)], points=True, code="TEN", me=o["me"])
        with store.db() as c:
            had = store.points_of(c, 1)
            line = store.one(c, "select id from lines where ord=?", x["id"])["id"]
        store.change_order({"id": x["id"], "do": "accept", "lines": [{"id": line, "qty": 1}]})
        with store.db() as c:
            self.assertEqual((store.one(c, "select points from orders where id=?", x["id"])["points"], store.points_of(c, 1) - had), (5000, 3400))

    def test_stock_that_moved_under_a_form(self):
        with store.db() as c:
            b = store.one(c, "select id, expiry from batches where item=?", self.atta)
        books.bill({"key": "s", "lines": [{"item": self.atta, "qty": 2}]})
        store.save_batch({"id": b["id"], "had": 5, "qty": 5, "expiry": b["expiry"], "price": 40})
        with store.db() as c:
            self.assertEqual(store.one(c, "select qty from batches where id=?", b["id"])["qty"], 3, "sold goods stay sold")
        p = books.buy({"name": "Jana", "lines": [{"item": self.big, "qty": 10, "total": 2000}]})
        line = books.supplier_page(p["supplier"])["purchases"][0]["lines"][0]["id"]
        books.send_back({"id": p["id"], "line": line, "qty": 8})
        with self.assertRaisesRegex(Bad, "Only 2"):
            books.send_back({"id": p["id"], "line": line, "qty": 3})

    def test_a_form_sent_twice_is_written_once(self):
        with mock.patch.object(store.WHO, "once", "/x k", create=True):
            for _ in range(2):
                doorstep.SHOP_POSTS["/api/shop/money"][1]({"what": "spent", "amount": 50, "who": "Rent"})
        with store.db() as c:
            self.assertEqual(books.drawer(c), -5000)

    def test_two_families_and_one_place(self):
        """A full round, or a family without a phone, still gets its milk."""
        store.save_round({"area": "Township", "time": "10:00", "days": "0123456", "places": 1})
        with store.db() as c:
            for n in (1, 2):
                c.execute("insert into customers(token,name,address,created) values(?,?,'C-1',0)", (f"f{n}", f"F{n}"))
        for n in (1, 2):
            home.standing({"me": f"f{n}", "do": "add", "item": self.atta, "qty": 1, "days": "0123456", "round": 1})
        with mock.patch("builtins.print"):
            self.assertEqual(len(home.make_standing()), 2)
        with store.db() as c:
            self.assertEqual(sorted(str(o["round"]) for o in store.rows(c, "select round from orders")), ["1", "None"])

    def test_a_name_that_is_a_number(self):
        store.add_person({"name": "Arup Das", "phone": "9844444444"})
        got = pen.read({"text": "Arup Das paid 200"})
        self.assertEqual((got["do"], got["amount"], got["people"][0]["name"]), ("paid", "200", "Arup Das"))

    def test_shops_live_apart(self):
        """`add` gives each shop its own folder, port and password, and never touches one that is there."""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(doorstep, "SHOPS", doorstep.Path(d)), mock.patch.object(store, "DATA", store.DATA), mock.patch("builtins.print"):
            for n, name in enumerate(("maa-tara", "nabin")):
                with mock.patch("sys.stdin", io.StringIO(f"password-{n}\n")):
                    doorstep.add_shop(name)
            self.assertEqual([(doorstep.SHOPS / x / "port").read_text() for x in ("maa-tara", "nabin")], ["8801", "8802"])
            self.assertNotEqual(*((doorstep.SHOPS / x / "password").read_text() for x in ("maa-tara", "nabin")))
            for bad in ("maa-tara", "../out", "Big Name"):
                with mock.patch("sys.stdin", io.StringIO("password-9\n")), self.assertRaises(SystemExit):
                    doorstep.add_shop(bad)

    def test_demo_fills_an_empty_shop(self):
        import demo
        with tempfile.TemporaryDirectory() as d, mock.patch.object(store, "DATA", doorstep.Path(d)), mock.patch("builtins.print"):
            store.setup()
            demo.fill()
            with store.db() as c:
                front = store.shop_front(c)
            self.assertTrue(len(front["items"]) >= 30 and front["pools"] and front["rounds"] and front["sets"])
            with self.assertRaises(SystemExit):
                demo.fill()


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.setup()
        doorstep.set_password("correct horse")
        cls.server = doorstep.ThreadingHTTPServer(("127.0.0.1", 0), doorstep.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.host = "127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, path, body=None, **headers):
        con = http.client.HTTPConnection(self.host)
        con.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Origin": "http://" + self.host} | headers)
        r = con.getresponse()
        raw = r.read()
        con.close()
        return r, raw

    def test_doors(self):
        self.assertEqual(self.call("/api/front")[0].status, 200)
        for path in doorstep.SHOP_GETS:
            self.assertEqual(self.call(path)[0].status, 401, path)
        for path in doorstep.SHOP_POSTS:
            self.assertEqual(self.call(path, {})[0].status, 401, path)
        self.assertEqual(self.call("/api/join", {}, Origin="https://evil.example")[0].status, 403)
        for path in ("/../store.py", "/%2e%2e/store.py", "/photos/../password", "/photos/x.jpg", "/store.py"):
            self.assertEqual(self.call(path)[0].status, 404, path)
        self.assertEqual(self.call("/api/signin", {"password": "wrong horse"})[0].status, 400)
        r, _ = self.call("/api/signin", {"password": "correct horse"}, **{"X-Forwarded-Proto": "https"})
        cookie = r.getheader("Set-Cookie")
        self.assertIn("HttpOnly; SameSite=Strict", cookie)
        self.assertIn("Secure", cookie)
        mine = {"Cookie": cookie.split(";")[0]}
        self.assertEqual(self.call("/api/shop/all", **mine)[0].status, 200)
        self.call("/api/signout", {}, **mine)
        self.assertEqual(self.call("/api/shop/all", **mine)[0].status, 401)

    def test_helpers_see_only_their_work(self):
        doorstep.save_staff({"name": "Bapi", "role": "rider", "password": "cycle and bell"})
        doorstep.save_staff({"name": "Rina", "role": "counter", "password": "counter and till"})
        jar = {}
        for name, word in (("Bapi", "cycle and bell"), ("rina", "counter and till"), ("", "correct horse")):
            r, _ = self.call("/api/signin", {"name": name, "password": word})
            jar[name] = {"Cookie": r.getheader("Set-Cookie").split(";")[0]}
        self.assertEqual(self.call("/api/signin", {"name": "Bapi", "password": "correct horse"})[0].status, 400, "the owner's password is not theirs")
        for path, (may, _) in {**doorstep.SHOP_GETS, **doorstep.SHOP_POSTS}.items():
            for name, role in (("Bapi", "rider"), ("rina", "counter")):
                if role not in may:
                    self.assertEqual(self.call(path, {} if path in doorstep.SHOP_POSTS else None, **jar[name])[0].status, 403, (path, role))
        self.assertEqual(self.call("/api/shop/export", **jar["rina"])[0].status, 401)
        self.assertEqual(self.call("/api/shop/export", **jar[""])[0].status, 200)
        i = store.save_item({"name": "Secret cost", "price": 10, "cost": 7, "qty": 5})["id"]
        self.assertNotIn(b'"cost"', self.call("/api/shop/all", **jar["rina"])[1])
        seen = json.loads(self.call("/api/shop/all", **jar["Bapi"])[1])
        self.assertEqual((seen["people"], seen["items"], seen["role"]), ([], [], "rider"))
        b = json.loads(self.call("/api/shop/bill", {"lines": [{"item": i, "qty": 1}]}, **jar["rina"])[1])
        self.assertEqual(b["by"], "Rina")
        self.assertIsNone(json.loads(self.call("/api/shop/day", **jar["rina"])[1])["drawer"])
        self.assertEqual(self.call("/api/shop/person", {"do": "credit", "id": 1, "on": True}, **jar["rina"])[0].status, 400)
        with store.db() as c:
            who = store.one(c, "select id from staff where name='Rina'")["id"]
            self.assertIn("Rina", {x["by"] for x in store.rows(c, "select by from log")})
        doorstep.save_staff({"id": who, "on": False})
        self.assertEqual(self.call("/api/shop/all", **jar["rina"])[0].status, 401, "out at once")

    def test_nonsense_is_answered(self):
        for path in doorstep.POSTS:
            for body in ({}, {"do": "x", "items": 5, "id": []}):
                self.assertEqual(self.call(path, body)[0].status, 200 if path == "/api/read" else 400, path)


if __name__ == "__main__":
    unittest.main()
