"""Before a storm: a text to customers in one ZIP code, with the number to call. No AI here.

Nothing is really sent: every text is only saved, so staff can see it.
To send real texts later, only deliver() changes. contacts.json is made up, and 555-01xx numbers belong to nobody.
"""
import datetime
import json
import pathlib

import claims

FILE = pathlib.Path(__file__).with_name("contacts.json")
CALL_US = "504-555-0142"
WAIT_HOURS = 12  # nobody gets the same warning twice in this time


def message(zip_code):
    """One text has room for 160 letters."""
    return (f"StormSense AI: Storm coming to {zip_code}. Save this number: {CALL_US}. "
            "Call if your home is damaged or the power is out. In danger? Call 911. Reply STOP to end.")


def plan(zip_code):
    """Who gets the text, and who does not, with the reason."""
    people = [c for c in json.loads(FILE.read_text()) if c["zip"] == zip_code]
    if not people:
        raise ValueError("We have no customers in this ZIP code.")
    gets, left_out = [], []
    for c in people:
        why = "They did not agree to get texts" if not c["agreed"] else "We have no phone number" if not c["phone"] else None
        (left_out if why else gets).append({"number": c["number"], "name": c["name"], "phone": "ends in " + c["phone"][-4:] if c["phone"] else "none", "why": why})
    return {"zip": zip_code, "gets": gets, "left_out": left_out, "words": message(zip_code)}


def deliver(phone, words):
    """Only saves the text for now. Nothing leaves this computer."""
    return "saved"


def history(db):
    return [{**dict(r), "people": json.loads(r["people"])} for r in db.execute("SELECT * FROM storm_texts ORDER BY id DESC").fetchall()]


def overview():
    """Everything the page needs."""
    zips = sorted({c["zip"] for c in json.loads(FILE.read_text())})
    return {"call": CALL_US, "zips": [plan(z) for z in zips], "sent": claims.run(history)}


def send(body):
    """A person presses send. They must have seen the same list and the same words."""
    who = str(body.get("who") or "").strip()[:60]
    if not who:
        raise ValueError("Write your name first.")
    p = plan(str(body.get("zip") or ""))
    if body.get("seen") != [g["number"] for g in p["gets"]] or body.get("words") != p["words"]:
        raise ValueError("The list just changed. Read it again, then send.")
    if not p["gets"]:
        raise ValueError("Nobody in this ZIP code can get a text.")
    phones = {c["number"]: c["phone"] for c in json.loads(FILE.read_text())}

    def work(db):
        last = next((h for h in history(db) if h["zip"] == p["zip"]), None)
        if last and datetime.datetime.fromisoformat(claims.now()) - datetime.datetime.fromisoformat(last["time"]) < datetime.timedelta(hours=WAIT_HOURS):
            raise ValueError(f"This ZIP code already got a text in the last {WAIT_HOURS} hours.")
        people = [{"number": g["number"], "name": g["name"], "phone": g["phone"], "state": deliver(phones[g["number"]], p["words"])} for g in p["gets"]]
        db.execute("INSERT INTO storm_texts (time, who, zip, words, people) VALUES (?,?,?,?,?)", (claims.now(), who, p["zip"], p["words"], json.dumps(people)))
    claims.run(work)
    return overview()
