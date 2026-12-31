"""Saves claims, and keeps the rules for what a person may approve.

The agent never approves anything. A person decides, and this code checks the decision.
Old decisions are never changed or deleted. A new decision is added below them.
"""
import datetime
import json
import os
import pathlib
import sqlite3
from contextvars import ContextVar

from damage import score
from decision_tree import RANK, SAFETY
from quote import CAUSES, PRICES, SEEN, for_customer, suggest, work_out

FILE = pathlib.Path(os.environ.get("STORMDESK_DB") or pathlib.Path(__file__).with_name("stormdesk.db"))
PLACE = ContextVar("place", default=None)  # online, every visitor has an own database. See online.py
CALL, HOTEL, QUOTE = "call", "hotel", "quote"
CHOICES = {CALL: ("done",), HOTEL: ("approve", "refuse", "ask"), QUOTE: ("approve", "refuse", "ask")}
HOLD_MINUTES = 15  # after this, a family that nobody helped is free again
PRICE_LIST = {"lines": {name: p[:3] for name, p in PRICES.items()}, "causes": CAUSES, "seen": SEEN}


def open_db():
    db = sqlite3.connect(PLACE.get() or FILE, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS claims (id INTEGER PRIMARY KEY, chat TEXT UNIQUE NOT NULL, created TEXT NOT NULL,
            version INTEGER NOT NULL, was_in_danger INTEGER NOT NULL, facts TEXT NOT NULL, policy TEXT, story TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id),
            version INTEGER NOT NULL, heard INTEGER NOT NULL, time TEXT NOT NULL, who TEXT NOT NULL,
            item TEXT NOT NULL, choice TEXT NOT NULL, amount INTEGER, words TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, step TEXT NOT NULL, time TEXT NOT NULL,
            state_kind TEXT NOT NULL, state BLOB NOT NULL, about_kind TEXT NOT NULL, about BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS storm_texts (id INTEGER PRIMARY KEY, time TEXT NOT NULL, who TEXT NOT NULL, zip TEXT NOT NULL,
            words TEXT NOT NULL, people TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS taking (id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id), time TEXT NOT NULL,
            who TEXT NOT NULL, act TEXT NOT NULL);
    """)
    if "quote" not in [c["name"] for c in db.execute("PRAGMA table_info(decisions)")]:
        try:
            db.execute("ALTER TABLE decisions ADD COLUMN quote TEXT")  # older files do not have it
        except sqlite3.OperationalError as error:
            if "duplicate" not in str(error):  # another request added it first
                raise
    return db


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def run(work):
    """Do some work on the database, all of it or nothing."""
    db = open_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        answer = work(db)
        db.execute("COMMIT")
        return answer
    finally:
        db.close()  # without COMMIT, nothing is kept


def save(chat_key, facts, policy, story):
    """Save a claim, or update it. If the facts change, old decisions no longer count."""
    facts, policy = json.dumps(facts, sort_keys=True), json.dumps(policy) if policy else None
    danger = int(story["result"]["result"] == SAFETY)

    def work(db):
        old = db.execute("SELECT * FROM claims WHERE chat = ?", (chat_key,)).fetchone()
        if not old:
            return db.execute("INSERT INTO claims (chat, created, version, was_in_danger, facts, policy, story) VALUES (?,?,1,?,?,?,?)",
                              (chat_key, now(), danger, facts, policy, json.dumps(story))).lastrowid
        changed = (old["facts"], old["policy"]) != (facts, policy)
        db.execute("UPDATE claims SET version = version + ?, was_in_danger = max(was_in_danger, ?), facts = ?, policy = ?, story = ? WHERE id = ?",
                   (int(changed), danger, facts, policy, json.dumps(story), old["id"]))
        return old["id"]
    return run(work)


def same_policy(db, claim_id, policy):
    """The other claims with the same policy."""
    return [r["id"] for r in db.execute("SELECT id FROM claims WHERE id != ? AND json_extract(policy, '$.number') = ? ORDER BY id", (claim_id, policy["number"]))]


def already_approved(db, claim_id, policy):
    """Hotel money approved on other claims with the same policy. The limit is for the whole policy."""
    total = 0
    for other in same_policy(db, claim_id, policy):
        last = db.execute("SELECT * FROM decisions WHERE claim = ? AND item = ? ORDER BY id DESC LIMIT 1", (other, HOTEL)).fetchone()
        total += last["amount"] if last and last["choice"] == "approve" else 0
    return total


def call_reasons(result, policy, danger_before):
    """Why a person must call. These are the promises that the agent made."""
    why = []
    if result["result"] == SAFETY:
        # Only the danger. Everything else can wait.
        return ["They may be in danger now"] + [f["words"] for f in result["found"] if f["level"] == SAFETY]
    if danger_before:
        why.append("They were in danger before. Check on them")
    why += [f"Not sure: {m['words']}" for m in result["missing"]]
    if not policy:
        why.append("We could not find the policy")
    elif not policy["active"]:
        why.append("There is a problem with the dates on the policy")
    else:
        why += [f"The policy has no {cause} cover. Check this, then tell them" for cause in result["causes"] if not policy[cause]]
    return why


def urgent(facts, result, unsafe, danger_before):
    """Who do we call first, and why? Plain rules, no AI. Returns (level, short name, reason)."""
    if result["result"] == SAFETY:
        words = ["Someone may be in danger"] if facts.get("in_danger") == "yes" else [f["words"] for f in result["found"] if f["level"] == SAFETY]
        return 1, "Call now", words[0] if words else "Someone may be in danger"
    if unsafe:
        return 1, "Call now", "We do not know if they are safe"
    if danger_before:
        return 2, "Today", "They were in danger before. Check on them"
    if facts.get("destroyed") == "yes":
        return 2, "Today", "The house is destroyed"
    if facts.get("cannot_sleep_there") == "yes":
        return 2, "Today", "They cannot sleep at home tonight"
    if RANK[result["at_least"]] >= RANK["Major Loss"]:
        return 2, "Today", next((f["words"] for f in result["found"] if f["level"] == result["at_least"]), "Big damage")
    return 3, "Next", next((f["words"] for f in result["found"]), "Small damage")


def hotel_check(db, claim_id, result, policy):
    """Returns (why it cannot be approved, what to be careful about, how much is left)."""
    if not policy:
        return "We have not found the policy yet.", [], 0
    if not policy["active"]:
        return "This policy is not active.", [], 0
    if not policy["hotel_limit"]:
        return "This policy has no hotel help.", [], 0
    causes = result["causes"]
    covered = [c for c in causes if policy[c]]
    if causes and not covered:
        return f"The policy has no {' or '.join(causes)} cover.", [], 0
    used = already_approved(db, claim_id, policy)
    left = policy["hotel_limit"] - used
    if left <= 0:
        return f"All ${used:,} of the hotel money is already approved on another claim.", [], 0
    careful = []
    if not causes:
        careful.append("We do not know what caused the damage. Write why you think it is covered.")
    elif len(covered) < len(causes):
        careful.append(f"Only {' and '.join(covered)} damage is covered. Write why the covered damage keeps them out of the home.")
    if used:
        careful.append(f"${used:,} is already approved on another claim. Write why they need more.")
    return None, careful, left


def quote_check(db, claim_id, facts, policy):
    """Returns (why we cannot make a quote, what to be careful about)."""
    if not policy:
        return "We have not found the policy yet.", []
    if not policy["active"]:
        return "This policy is not active.", []
    if facts.get("destroyed") == "yes":
        return "The house is destroyed. This price list is only for repairs.", []
    others = []
    for other in same_policy(db, claim_id, policy):
        last = db.execute("SELECT choice FROM decisions WHERE claim = ? AND item = ? ORDER BY id DESC LIMIT 1", (other, QUOTE)).fetchone()
        others += [str(other)] if last and last["choice"] == "approve" else []
    return None, [f"This policy already has a quote on claim {', '.join(others)}. Write why this is different damage."] if others else []


def same_person(a, b):
    return " ".join(a.lower().split()) == " ".join(b.lower().split())


def holder(db, claim_id):
    """Who has this family now? Nobody, if they gave it back, or took it long ago and did nothing."""
    last = db.execute("SELECT * FROM taking WHERE claim = ? ORDER BY id DESC LIMIT 1", (claim_id,)).fetchone()
    if not last or last["act"] != "took":
        return None
    did = db.execute("SELECT max(time) AS t FROM decisions WHERE claim = ? AND time >= ?", (claim_id, last["time"])).fetchone()["t"]
    age = datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(did or last["time"])
    return {"who": last["who"], "time": last["time"]} if age < datetime.timedelta(minutes=HOLD_MINUTES) else None


def write_taking(db, claim_id, who, act):
    db.execute("INSERT INTO taking (claim, time, who, act) VALUES (?,?,?,?)", (claim_id, now(), who, act))


def name_of(body):
    who = " ".join(str(body.get("who") or "").split())[:60]
    if not who:
        raise ValueError("Write your name first.")
    return who


def take(body):
    """Take a family, or give it back. seen: who had it on the screen, so nobody takes it from a colleague by mistake."""
    who, act = name_of(body), body.get("act")

    def work(db):
        row = db.execute("SELECT * FROM claims WHERE id = ?", (body.get("claim") if type(body.get("claim")) is int else None,)).fetchone()
        if not row or act not in ("took", "gave back"):
            raise ValueError("Unknown claim")
        has = holder(db, row["id"])
        mine = has and same_person(has["who"], who)
        if act == "gave back" and not mine:
            raise ValueError("You do not have this family.")
        if act == "took":
            if show(db, row)["state"] != "waiting":
                raise ValueError("There is nothing to do here now.")
            if has and not mine and body.get("seen") != has["who"]:
                raise ValueError(f"{has['who']} just took this family.")
        if act == "gave back" or not mine:
            write_taking(db, row["id"], who, act)
        return show(db, row)
    return run(work)


def next_family(body):
    """The most urgent family that nobody else has. Two people who press at the same moment get two families."""
    who = name_of(body)

    def work(db):
        for claim in in_order(db):
            if claim["state"] == "waiting" and (not claim["holder"] or same_person(claim["holder"]["who"], who)):
                if not claim["holder"]:
                    write_taking(db, claim["id"], who, "took")
                return {"claim": claim["id"]}
        return {"claim": None}
    return run(work)


def show(db, row):
    """Everything that the approval screen needs for one claim."""
    story, policy = json.loads(row["story"]), json.loads(row["policy"]) if row["policy"] else None
    result, history = story["result"], [{**dict(d), "quote": json.loads(d["quote"]) if d["quote"] else None} for d in db.execute("SELECT * FROM decisions WHERE claim = ? ORDER BY id", (row["id"],))]
    heard = sum(m["who"] == "customer" for m in story["messages"])
    last = {d["item"]: d for d in history}
    items = []

    def add(item, title, **more):
        d = last.get(item)
        state = "waiting"
        if d and d["version"] == row["version"]:
            state = "done" if d["choice"] != "ask" else "asked" if heard <= d["heard"] else "waiting"
        news = None
        if d and state == "waiting":
            news = "The customer answered. Read the chat, then decide." if d["version"] == row["version"] else "The story changed after the last decision. Please decide again."
        items.append({"item": item, "title": title, "state": state, "news": news, "last": d, **more})

    why = call_reasons(result, policy, row["was_in_danger"] and CALL not in last)
    if why:
        add(CALL, "Call this family", why=why)
    unsafe = result["result"] == SAFETY or any(m["level"] == SAFETY for m in result["missing"])
    needs = any("hotel money" in j["job"] for j in result["jobs"])
    approved_before = HOTEL in last and last[HOTEL]["choice"] == "approve"
    if not unsafe and (needs or approved_before):
        blocked, careful, left = hotel_check(db, row["id"], result, policy)
        if not needs:
            careful.append("The new story does not need a hotel. Write why, or refuse it.")
        add(HOTEL, "Hotel money", why=[f["words"] for f in result["found"]], blocked=blocked, careful=careful, left=left)

    facts = json.loads(row["facts"])
    quoted_before = QUOTE in last and last[QUOTE]["choice"] == "approve"
    if not unsafe and (suggest(facts) or facts.get("destroyed") == "yes" or quoted_before):
        blocked, careful = quote_check(db, row["id"], facts, policy)
        add(QUOTE, "Repair quote", why=[f["words"] for f in result["found"]], blocked=blocked, careful=careful, suggest=suggest(facts))

    states = [i["state"] for i in items]
    rank = RANK[SAFETY] if result["result"] == SAFETY else 4.5 if unsafe else RANK[result["at_least"]]
    level, name, reason = urgent(facts, result, unsafe, row["was_in_danger"] and CALL not in last)
    state = "waiting" if "waiting" in states else "asked" if "asked" in states else "done"
    return {"urgent": {"level": level, "name": name, "why": reason, "hurt": facts.get("in_danger") == "yes", "damage": score(facts)["percent"]},
            "phone": row["chat"].startswith("call-"), "id": row["id"], "created": row["created"], "version": row["version"], "rank": rank, "policy": policy, "items": items,
            "state": state, "holder": holder(db, row["id"]) if state == "waiting" else None,
            "taking": [dict(t) for t in db.execute("SELECT time, who, act FROM taking WHERE claim = ? ORDER BY id", (row["id"],))], "history": history, **story}


def order(claim):
    """People in danger first. Then the biggest loss, then the most damage, then who came first.

    For people in danger the damage does not count: a gas smell with no damage is as urgent as a broken roof.
    """
    u = claim["urgent"]
    return ({"waiting": 0, "asked": 1, "done": 2}[claim["state"]], u["level"], -claim["rank"], not u["hurt"], 0 if u["level"] == 1 else -u["damage"], claim["id"])


def in_order(db):
    return sorted([show(db, row) for row in db.execute("SELECT * FROM claims").fetchall()], key=order)


def all_claims():
    """Every claim, in the order that staff should work."""
    return run(in_order)


def decide_item(body):
    """A person decides. The code refuses anything that the policy does not allow."""
    item, choice = body.get("item"), body.get("choice")
    who, words = str(body.get("who") or "").strip()[:60], str(body.get("words") or "").strip()[:500]
    amount = body.get("amount")
    if not isinstance(item, str) or choice not in CHOICES.get(item, ()):
        raise ValueError("Unknown decision")
    if not who:
        raise ValueError("Write your name first.")

    def work(db):
        row = db.execute("SELECT * FROM claims WHERE id = ?", (body.get("claim") if type(body.get("claim")) is int else None,)).fetchone()
        claim = show(db, row) if row else None
        found = next((i for i in claim["items"] if i["item"] == item), None) if claim else None
        if not found:
            raise ValueError("There is nothing to decide here any more.")
        has = claim["holder"]
        if has and not same_person(has["who"], who):
            raise ValueError(f"{has['who']} has this family. Take it over first.")
        heard = sum(m["who"] == "customer" for m in claim["messages"])
        # The person must have seen the newest story, the newest message and the newest decision.
        if (body.get("version"), body.get("heard"), body.get("last")) != (row["version"], heard, found["last"] and found["last"]["id"]):
            raise ValueError("This claim just changed. Read it again, then decide.")
        money = quote = None
        if choice == "approve":
            if found["blocked"]:
                raise ValueError(found["blocked"])
            if item == QUOTE:
                quote = work_out(body.get("lines"), body.get("seen"), claim["policy"])
                if amount != quote["pays"]:  # the person must approve the number that they saw
                    raise ValueError("The quote changed. Work it out again, then approve.")
            elif type(amount) is not int or not 1 <= amount <= found["left"]:
                raise ValueError(f"Write a whole amount from $1 to ${found['left']:,}.")
            if found["careful"] and not words:
                raise ValueError("Please write why. See the warning above.")
            money = amount
        elif not words:
            raise ValueError({"refuse": "Write the reason. The customer will see it.", "ask": "Write your question for the customer.",
                              "done": "Write what they told you."}[choice])
        db.execute("INSERT INTO decisions (claim, version, heard, time, who, item, choice, amount, words, quote) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (row["id"], row["version"], heard, now(), who, item, choice, money, words, json.dumps(quote) if quote else None))
        after = show(db, row)
        if after["state"] == "waiting" and not has:
            write_taking(db, row["id"], who, "took")  # there is more to do, and they already started
        elif after["state"] != "waiting" and has:
            write_taking(db, row["id"], who, "finished")
        return show(db, row)
    return run(work)


def draft_quote(body):
    """Work out a quote without saving it."""
    def work(db):
        row = db.execute("SELECT policy FROM claims WHERE id = ?", (body.get("claim") if type(body.get("claim")) is int else None,)).fetchone()
        if not row or not row["policy"]:
            raise ValueError("We have not found the policy yet.")
        return work_out(body.get("lines"), body.get("seen"), json.loads(row["policy"]))
    return run(work)


def tell(d):
    """One decision, in words for the customer."""
    about = "hotel help" if d["item"] == HOTEL else "repair quote"
    if d["choice"] == "ask":
        return f"A person has a question about your {about}: {d['words']}"
    if d["choice"] == "refuse":
        return f"A person checked your {about} and could not approve it. The reason: {d['words']}"
    if d["item"] == QUOTE:
        return for_customer(json.loads(d["quote"]))
    return f"Good news. A person approved hotel help for you, up to ${d['amount']:,} in total."


def quote_now(chat_key):
    """The approved quote, if it still counts."""
    def work(db):
        d = db.execute("SELECT d.*, c.version AS newest FROM decisions d JOIN claims c ON c.id = d.claim WHERE c.chat = ? AND d.item = ? ORDER BY d.id DESC LIMIT 1",
                       (chat_key, QUOTE)).fetchone()
        return tell(d) if d and d["choice"] == "approve" and d["version"] == d["newest"] else None
    return run(work)


def news(chat_key):
    """What the customer may see. Staff names and private notes are left out."""
    def work(db):
        rows = db.execute("SELECT d.* FROM decisions d JOIN claims c ON c.id = d.claim WHERE c.chat = ? AND d.item != ? ORDER BY d.id",
                          (chat_key, CALL)).fetchall()
        return [{"id": d["id"], "text": tell(d)} for d in rows]
    return run(work)
