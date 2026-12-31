"""Staff sign in. The app never saves a password, only a scrambled form that cannot be turned back.

The first person makes the first account and becomes the manager. After that, only the manager adds people.
The name on every decision comes from the sign in, not from the page, so nobody can act as somebody else.
"""
import hashlib
import hmac
import secrets
import threading
import time

import claims

HOURS = 8           # one shift, then sign in again
TRIES, REST = 5, 300  # 5 wrong passwords, then wait 5 minutes
SHORTEST = 10
WRONG = "The name or the password is not right."
_wrong = {}         # name: (how many, when the last one was)
_lock = threading.Lock()


class NotAllowed(ValueError):
    """Signed in, but not as the manager."""


def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS staff (id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT UNIQUE NOT NULL,
        salt BLOB NOT NULL, scrambled BLOB NOT NULL, manager INTEGER NOT NULL, active INTEGER NOT NULL, created TEXT NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS signed_in (ticket TEXT PRIMARY KEY, staff INTEGER NOT NULL REFERENCES staff(id), ends REAL NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS staff_log (id INTEGER PRIMARY KEY, time TEXT NOT NULL, who TEXT NOT NULL, act TEXT NOT NULL)")


def run(work):
    def with_tables(db):
        tables(db)
        return work(db)
    return claims.run(with_tables)


def clean(name):
    return " ".join(str(name or "").split())[:60]


def key_of(name):
    return clean(name).casefold()


def scramble(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def ticket_id(ticket):
    """The database keeps only this, so a stolen database cannot be used to sign in."""
    return hashlib.sha256(ticket.encode()).hexdigest()


def note(db, who, act):
    db.execute("INSERT INTO staff_log (time, who, act) VALUES (?,?,?)", (claims.now(), who, act))


def is_new():
    """True until the first account is made."""
    return run(lambda db: not db.execute("SELECT 1 FROM staff").fetchone())


def check_new(name, password):
    name = clean(name)
    if not name:
        raise ValueError("Write a name.")
    if not isinstance(password, str) or len(password) < SHORTEST:
        raise ValueError(f"The password needs at least {SHORTEST} letters or numbers.")
    if len(password) > 200:
        raise ValueError("That password is too long.")
    if key_of(name) in password.casefold() and len(password) < len(name) + 6:
        raise ValueError("Do not use the name as the password.")
    return name


def insert(db, name, password, manager):
    salt = secrets.token_bytes(16)
    db.execute("INSERT INTO staff (name, key, salt, scrambled, manager, active, created) VALUES (?,?,?,?,?,1,?)",
               (name, key_of(name), salt, scramble(password, salt), int(manager), claims.now()))


def first(name, password):
    """The first account. It works only once."""
    name = check_new(name, password)

    def work(db):
        if db.execute("SELECT 1 FROM staff").fetchone():
            raise ValueError("The first account is already there. Please sign in.")
        insert(db, name, password, True)
        note(db, name, "made the first account")
    run(work)
    return sign_in(name, password)


def count_try(key):
    """Count one try before the check, so many tries at the same moment do not help. Customers use this too."""
    key = (claims.PLACE.get(), key)
    with _lock:
        for old in [k for k, (_, at) in _wrong.items() if time.time() - at > REST]:
            del _wrong[old]
        count = _wrong.get(key, (0, 0))[0]
        if count >= TRIES:
            raise ValueError("Too many wrong tries. Wait 5 minutes, then try again.")
        _wrong[key] = (count + 1, time.time())


def forget_tries(key):
    with _lock:
        _wrong.pop((claims.PLACE.get(), key), None)


def sign_in(name, password):
    """Returns a secret ticket for the browser."""
    key, password = key_of(name), password if isinstance(password, str) else ""
    count_try(key)
    person = run(lambda db: db.execute("SELECT * FROM staff WHERE key = ?", (key,)).fetchone())
    # The same work for a name that does not exist, so the time does not show which names are real.
    scrambled = scramble(password[:200], person["salt"] if person else b"0" * 16)
    if not person or not person["active"] or not hmac.compare_digest(scrambled, person["scrambled"]):
        raise ValueError(WRONG)
    forget_tries(key)
    ticket = secrets.token_urlsafe(32)

    def work(db):
        db.execute("DELETE FROM signed_in WHERE ends < ?", (time.time(),))
        db.execute("INSERT INTO signed_in (ticket, staff, ends) VALUES (?,?,?)", (ticket_id(ticket), person["id"], time.time() + HOURS * 3600))
        note(db, person["name"], "signed in")
    run(work)
    return ticket


def who_is(ticket):
    """The person with this ticket, or None."""
    if not ticket:
        return None
    row = run(lambda db: db.execute("SELECT s.name, s.manager FROM signed_in t JOIN staff s ON s.id = t.staff WHERE t.ticket = ? AND t.ends > ? AND s.active = 1",
                                    (ticket_id(ticket), time.time())).fetchone())
    return {"name": row["name"], "manager": bool(row["manager"])} if row else None


def sign_out(ticket):
    person = who_is(ticket)

    def work(db):
        db.execute("DELETE FROM signed_in WHERE ticket = ?", (ticket_id(ticket or ""),))
        if person:
            note(db, person["name"], "signed out")
    run(work)


def only_manager(me):
    if not me["manager"]:
        raise NotAllowed("Only the manager can do this.")


def team(me):
    only_manager(me)
    return run(lambda db: {"people": [{"name": r["name"], "manager": bool(r["manager"]), "active": bool(r["active"])} for r in db.execute("SELECT * FROM staff ORDER BY manager DESC, key")],
                           "log": [dict(r) for r in db.execute("SELECT time, who, act FROM staff_log ORDER BY id DESC LIMIT 12")]})


def change_team(me, body):
    """The manager adds a person, gives a new password, or turns an account off. Nobody is deleted, so old decisions keep their name."""
    only_manager(me)
    act, name = body.get("act"), clean(body.get("name"))
    if act not in ("add", "password", "off"):
        raise ValueError("Unknown choice")
    if act != "off":
        name = check_new(name, body.get("password"))

    def work(db):
        person = db.execute("SELECT * FROM staff WHERE key = ?", (key_of(name),)).fetchone()
        if act == "add":
            if person:
                raise ValueError(f"{person['name']} already has an account.")
            insert(db, name, body["password"], False)
            return note(db, me["name"], f"added {name}")
        if not person:
            raise ValueError("I cannot find this person.")
        if act == "off" and person["manager"]:
            raise ValueError("The manager's account must stay on.")
        db.execute("DELETE FROM signed_in WHERE staff = ?", (person["id"],))  # they must sign in again
        if act == "off":
            db.execute("UPDATE staff SET active = 0 WHERE id = ?", (person["id"],))
            return note(db, me["name"], f"turned off the account of {person['name']}")
        salt = secrets.token_bytes(16)
        db.execute("UPDATE staff SET salt = ?, scrambled = ?, active = 1 WHERE id = ?", (salt, scramble(body["password"], salt), person["id"]))
        note(db, me["name"], f"gave {person['name']} a new password")
    run(work)
    return team(me)
