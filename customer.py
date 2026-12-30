"""Customer sign in. A customer makes an account with the policy number, the ZIP code and an own password.

Nobody needs an account to report damage: the chat and the call are always open. An account is only for looking later.
A customer sees only the claims of the own policy, and never a staff name or a private staff note.
Customers and staff have separate accounts, separate tickets and separate tables, so one can never open the other.
"""
import hmac
import json
import secrets
import time

import claims
import staff
from decision_tree import SAFETY
from mcp_client import ToolDown, find_policy
from policy_tool import read_details

HOURS = 2  # shorter than staff: families often share a phone or a computer
WRONG = "The policy number or the password is not right."
NO_MATCH = "The policy number and the ZIP code do not match."  # we never say which one was wrong


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS customers (number TEXT PRIMARY KEY, zip TEXT NOT NULL, salt BLOB NOT NULL,
        scrambled BLOB NOT NULL, created TEXT NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS customer_signed_in (ticket TEXT PRIMARY KEY, number TEXT NOT NULL REFERENCES customers(number), ends REAL NOT NULL)")


def run(work):
    def with_tables(db):
        tables(db)
        return work(db)
    return claims.run(with_tables)


def number_of(text):
    return read_details(str(text or "")[:60], asked=True)[0] or ""


def policy_of(number, zip_code):
    try:
        return find_policy(number, zip_code)
    except ToolDown:
        raise ValueError("The policy system does not answer now. Please try again soon. You can still use the chat.") from None


def give_ticket(number):
    ticket = secrets.token_urlsafe(32)

    def work(db):
        db.execute("DELETE FROM customer_signed_in WHERE ends < ?", (time.time(),))
        db.execute("INSERT INTO customer_signed_in VALUES (?,?,?)", (staff.ticket_id(ticket), number, time.time() + HOURS * 3600))
    run(work)
    return ticket


def new(body):
    """Make an account. The policy number and the ZIP code must belong together."""
    number, zip_code, password = number_of(body.get("number")), str(body.get("zip") or "").strip(), body.get("password")
    if not number or not (len(zip_code) == 5 and zip_code.isascii() and zip_code.isdigit()):
        raise ValueError("Write a policy number like SD-1001 and a ZIP code with 5 digits.")
    staff.check_new(number, password)
    staff.count_try(("customer", number))  # so nobody can try every ZIP code
    if not policy_of(number, zip_code):
        raise ValueError(NO_MATCH)
    salt = secrets.token_bytes(16)
    scrambled = staff.scramble(password, salt)

    def work(db):
        if db.execute("SELECT 1 FROM customers WHERE number = ?", (number,)).fetchone():
            raise ValueError("This policy already has an account. Please sign in.")
        db.execute("INSERT INTO customers VALUES (?,?,?,?,?)", (number, zip_code, salt, scrambled, claims.now()))
    run(work)
    staff.forget_tries(("customer", number))
    return give_ticket(number)


def sign_in(body):
    """Returns a secret ticket for the browser."""
    number, password = number_of(body.get("number")), body.get("password")
    password = password if isinstance(password, str) else ""
    staff.count_try(("customer", number))
    person = run(lambda db: db.execute("SELECT * FROM customers WHERE number = ?", (number,)).fetchone())
    # The same work when there is no account, so the time does not show which policies have one.
    scrambled = staff.scramble(password[:200], person["salt"] if person else b"0" * 16)
    if not person or not hmac.compare_digest(scrambled, person["scrambled"]):
        raise ValueError(WRONG)
    staff.forget_tries(("customer", number))
    return give_ticket(number)


def who_is(ticket):
    """The policy number and ZIP code behind this ticket, or None."""
    if not ticket:
        return None
    row = run(lambda db: db.execute("SELECT c.number, c.zip FROM customer_signed_in t JOIN customers c ON c.number = t.number WHERE t.ticket = ? AND t.ends > ?",
                                    (staff.ticket_id(ticket), time.time())).fetchone())
    return dict(row) if row else None


def sign_out(ticket):
    run(lambda db: db.execute("DELETE FROM customer_signed_in WHERE ticket = ?", (staff.ticket_id(ticket or ""),)) and None)


def status(claim):
    """Where the claim is now, in words for the customer. Returns (kind, short words, what comes next)."""
    if claim["result"]["result"] == SAFETY:
        return "danger", "Safety first", "If anyone is in danger, call 911 now. A person will call you."
    if claim["state"] == "asked":
        return "asked", "We have a question", "Open the chat to answer it."
    if claim["state"] == "done" and claim["history"]:
        return "done", "Checked", "A person has checked your claim."
    if claim["state"] == "done":
        return "done", "Saved", "We have your claim. There is nothing for you to do now."
    if claim["holder"]:
        return "waiting", "A person is on it", "Somebody is working on your claim now."
    return "waiting", "Waiting for a person", "A person will read your claim. Families in danger go first."


def for_page(claim, chat):
    """Only what the customer told us, and the answers. Everything here is chosen by name, so new staff facts stay private."""
    kind, words, after = status(claim)
    said = [{"question": f["question"], "answer": f["answer"] + " feet" if f["answer"].isdigit() else {"yes": "Yes", "no": "No"}.get(f["answer"], "Not sure")}
            for f in claim["form"] if f["answer"] != "not said"]
    return {"id": claim["id"], "chat": chat, "created": claim["created"], "phone": claim["phone"], "status": {"kind": kind, "words": words, "next": after},
            "said": said, "problems": [a["problem"] for a in claim["also"]],
            "news": [{"time": d["time"], "text": claims.tell({**d, "quote": json.dumps(d["quote"])})} for d in claim["history"] if d["item"] != claims.CALL]}


def my_claims(me):
    """The claims of this policy only. The number comes from the ticket, never from the page."""
    try:
        policy = find_policy(me["number"], me["zip"])
    except ToolDown:
        policy = None  # the claims still show

    def work(db):
        rows = db.execute("SELECT * FROM claims WHERE json_extract(policy, '$.number') = ? AND json_extract(policy, '$.zip') = ? ORDER BY id DESC", (me["number"], me["zip"])).fetchall()
        return [for_page(claims.show(db, row), row["chat"]) for row in rows]
    return {"number": me["number"], "policy": policy, "claims": run(work)}
