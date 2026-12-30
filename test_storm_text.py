"""Tests the storm text, on a database that is thrown away. Run: python3 test_storm_text.py"""
import json, os, pathlib, re, tempfile, threading
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"] = str(pathlib.Path(FOLDER.name) / "test.db")
import claims
import storm_text as s

everyone = json.loads(s.FILE.read_text())
def go(z, who="Sam", **more):
    p = s.plan(z); return s.send({"zip": z, "who": who, "seen": [g["number"] for g in p["gets"]], "words": p["words"], **more})
def refused(text, *a, **k):
    before = len(s.overview()["sent"])
    try: go(*a, **k)
    except ValueError as e: assert text in str(e), e
    else: raise AssertionError(f"allowed: {a} {k}")
    assert len(s.overview()["sent"]) == before

# Only people in this ZIP code, who agreed, with a phone number. Everybody else has a reason.
for z in {c["zip"] for c in everyone}:
    p = s.plan(z); here = [c for c in everyone if c["zip"] == z]
    assert [g["number"] for g in p["gets"]] == [c["number"] for c in here if c["agreed"] and c["phone"]]
    assert len(p["gets"]) + len(p["left_out"]) == len(here) and all(x["why"] for x in p["left_out"])
    assert len(p["words"]) <= 160 and s.CALL_US in p["words"] and "911" in p["words"] and "STOP" in p["words"] and z in p["words"]
assert all(re.fullmatch(r"504-555-01\d\d", c["phone"]) for c in everyone if c["phone"]) and re.fullmatch(r"504-555-01\d\d", s.CALL_US)  # numbers that belong to nobody
assert not re.search(r"504-555-0(?!142)\d{3}", json.dumps(s.overview()))  # full phone numbers of customers never reach the page

# A person sends it, after seeing the list.
refused("name", "11111", who=" "); refused("changed", "11111", seen=[]); refused("changed", "11111", words="Hello"); refused("changed", "11111", seen=["SD-1012"])
refused("Nobody", "44444")
for bad in ("05555", "", "11111 "):
    try: s.send({"zip": bad, "who": "Sam"}); raise SystemExit("allowed")
    except ValueError as e: assert "no customers" in str(e)
r = go("11111"); assert len(r["sent"]) == 1 and [p["state"] for p in r["sent"][0]["people"]] == ["saved"] * 3 and r["sent"][0]["who"] == "Sam"
refused("already got", "11111"); assert len(go("22222")["sent"]) == 2

# Two people press send at the same moment: only one goes out.
out = []
def press():
    try: go("33333"); out.append("sent")
    except ValueError: out.append("refused")
both = [threading.Thread(target=press) for _ in range(2)]; [t.start() for t in both]; [t.join() for t in both]
assert sorted(out) == ["refused", "sent"], out
# After 12 hours it may go out again.
claims.run(lambda db: db.execute("UPDATE storm_texts SET time = '2026-01-01T00:00:00-05:00'")); assert len(go("11111")["sent"]) == 4
print("All storm text tests pass")
