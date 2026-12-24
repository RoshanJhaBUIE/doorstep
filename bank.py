"""Cheques and loans.

A cheque lowers the khata, or what is owed to a supplier, on the day it changes hands. The bank account moves only when the cheque clears. When it bounces the old due comes back.
A loan is money that must go back: only its interest is a cost.
"""
import calendar
from datetime import date

import store
from store import Bad, cash_book, need, now, one, paise, rows, text, today

NEXT = {("in", "hand"): ("bank", "cleared", "bounced", "cancelled"), ("in", "bank"): ("cleared", "bounced"), ("out", "hand"): ("cleared", "bounced", "cancelled")}


# ---- cheques

def other_side(c, x, amount, what):
    """The khata of the family, or the account of the supplier. Somebody else has none."""
    if x["kind"] == "customer":
        c.execute("insert into ledger(customer,t,amount,what) values(?,?,?,?)", (x["who"], now().timestamp(), amount, what))
    elif x["kind"] == "supplier":
        c.execute("insert into sledger(supplier,t,amount,what,ref) values(?,?,?,?,?)", (x["who"], now().timestamp(), amount, what, x.get("id")))


def write(b):
    """A cheque from a family, one for a supplier, or one from or to anybody else."""
    kind, way = b.get("kind"), "out" if b.get("kind") == "supplier" or b.get("way") == "out" else "in"
    n = paise(b.get("amount"), "the amount")
    if not n:
        raise Bad("Write the amount.")
    with store.db() as c:
        if kind in ("customer", "supplier"):
            k = need(c, kind + "s", b.get("id"), "family" if kind == "customer" else "supplier")
            who, name = k["id"], k["name"]
        else:
            kind, who, name = "other", None, text(b.get("name"), 60, "the name")
        x = {"way": way, "kind": kind, "who": who, "name": name, "amount": n, "no": text(b.get("no"), 12, "the number of the cheque"), "bank": text(b.get("bank"), 40), "day": store.expiry(b.get("day")) or str(today()), "state": "hand", "t": now().timestamp(), "by": store.by()}
        if one(c, "select 1 from cheques where way=? and no=? and name=? and amount=? and state in ('hand','bank')", way, x["no"], name, n):
            raise Bad(f"Cheque {x['no']} is in the book already.")
        c.execute(f"insert into cheques({','.join(x)}) values({','.join('?' * len(x))})", tuple(x.values()))
        other_side(c, x, -n, "cheque")
    return {}


def step(b):
    """To the bank, cleared, bounced, or given back."""
    with store.db() as c:
        x, to = need(c, "cheques", b.get("id"), "cheque"), b.get("to")
        if to not in NEXT.get((x["way"], x["state"]), ()):
            raise Bad("This cheque has moved on already. Reload the page.")
        c.execute("update cheques set state=?, moved=? where id=?", (to, now().timestamp(), x["id"]))
        if to == "cleared":
            what = {"customer": "khata", "supplier": "supplier"}.get(x["kind"]) or ("income" if x["way"] == "in" else "spent")
            cash_book(c, x["amount"] if x["way"] == "in" else -x["amount"], "bank", what, x["name"], f"cheque {x['no']}", x["who"])
        elif to in ("bounced", "cancelled"):
            other_side(c, x, x["amount"], "bounced")
        if to == "bounced":
            cash_book(c, -paise(b.get("fee") or 0, "what the bank charged"), "bank", "spent", "Bank charges", f"cheque {x['no']} of {x['name']}")
            again = paise(b.get("charge") or 0, "what they pay for it")
            if again and x["kind"] == "customer":
                other_side(c, x, again, "charge")
    return {}


def save_cheque(b):
    return step(b) if b.get("to") else write(b)


def waiting(c, way):
    return one(c, "select coalesce(sum(amount),0) n from cheques where way=? and state in ('hand','bank')", way)["n"]


# ---- loans

LOANS = "select l.*, l.amount-(select coalesce(sum(principal),0) from loanpays p where p.loan=l.id) 'left', (select coalesce(sum(interest),0) from loanpays p where p.loan=l.id) interest, (select count(*) from loanpays p where p.loan=l.id and (p.interest>0 or l.rate=0)) n from loans l"


def instalment(amount, rate, months):
    """The same amount every month, up to a whole rupee, so that nothing is left after the last one."""
    r = rate / 1200
    each = amount * r / (1 - (1 + r) ** -months) if r else amount / months
    return int(-(-each // 100) * 100)


def after(day, months):
    d = date.fromisoformat(day)
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))


def loans(c):
    """Each loan with what is left, the next instalment, and the interest in it. A payment that is only capital does not count as an instalment."""
    out = []
    for x in rows(c, LOANS + " order by l.id desc"):
        x["next"] = str(after(x["start"], x["n"] + 1)) if x["left"] > 0 else None
        x["part"] = round(x["left"] * x["rate"] / 1200)
        x["pay"] = min(x["emi"], x["left"] + x["part"]) if x["emi"] else 0
        x["pays"] = rows(c, "select t, principal, interest from loanpays where loan=? order by id desc limit 60", x["id"])
        out.append(x)
    return out


def save_loan(b):
    with store.db() as c:
        if b.get("do") == "pay":
            x = one(c, LOANS + " where l.id=?", int(b["id"]))
            if not x:
                raise Bad("That loan is gone.")
            n, part = paise(b.get("amount"), "the amount"), paise(b.get("interest") or 0, "the interest")
            if not n or part > n:
                raise Bad("The interest is a part of what you paid.")
            if n - part > x["left"]:
                raise Bad(f"Only ₹{x['left'] / 100:g} of this loan is left.")
            way = b.get("way") if b.get("way") in ("cash", "upi", "bank") else "bank"
            c.execute("insert into loanpays(loan,t,principal,interest) values(?,?,?,?)", (x["id"], now().timestamp(), n - part, part))
            cash_book(c, part - n, way, "loan", x["name"], "loan paid back", x["id"])
            cash_book(c, -part, way, "interest", x["name"], "interest", x["id"])
            return {}
        name, n, months = text(b.get("name"), 60, "who lent it"), paise(b.get("amount"), "the amount"), store.number(b.get("months") or 0, "the months", 480)
        if not n:
            raise Bad("Write the amount.")
        try:
            rate = float(store.decimal(b.get("rate") or 0))
        except (ValueError, ArithmeticError) as e:
            raise Bad("Write the interest as a number, for example 11.5.") from e
        if not 0 <= rate <= 100:
            raise Bad("The interest is between 0 and 100 percent a year.")
        emi = paise(b["emi"], "the instalment") if str(b.get("emi") or "").strip() else instalment(n, rate, months) if months else 0
        if emi and emi <= n * rate / 1200:
            raise Bad("That instalment does not even pay the interest.")
        i = c.execute("insert into loans(name,amount,rate,emi,start,t,by) values(?,?,?,?,?,?,?)", (name, n, rate, emi, store.expiry(b.get("start")) or str(today()), now().timestamp(), store.by())).lastrowid
        if not b.get("old"):             # an old loan was spent long ago: only what is left of it is written down
            cash_book(c, n, b.get("way") if b.get("way") in ("cash", "upi", "bank") else "bank", "loan", name, "loan taken", i)
    return {}


def page(q):
    with store.db() as c:
        return {"cheques": rows(c, "select * from cheques where state in ('hand','bank') order by day, id") + rows(c, "select * from cheques where state not in ('hand','bank') order by moved desc limit 60"), "loans": loans(c)}


def coming(c, day):
    """Cheques and instalments of one coming day, for the look ahead: (who, amount), out is negative."""
    out = [(x["name"], x["amount"] if x["way"] == "in" else -x["amount"]) for x in rows(c, "select name, amount, way from cheques where state in ('hand','bank') and max(day,?)=?", str(today() + store.timedelta(1)), str(day))]
    for x in loans(c):
        if x["pay"] and max(x["next"], str(today() + store.timedelta(1))) == str(day):
            out.append((x["name"], -x["pay"]))
    return out
