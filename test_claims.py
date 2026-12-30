"""Tests saving claims and the approval rules, on a database that is thrown away. Run: python3 test_claims.py"""
import os, pathlib, sqlite3, tempfile, threading
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"] = str(pathlib.Path(FOLDER.name) / "test.db")
import claims
from decision_tree import decide
import quote
from policy_tool import cover_answers, find_policy

SAFE = dict(in_danger="no", fire_or_gas="no", water_near_electrics="no", power_out="yes", destroyed="no",
            needs_power_for_medical="no", water_feet=0)
P = {n: find_policy(f"SD-100{n}", z) for n, z in ((1, "11111"), (2, "22222"), (3, "33333"), (4, "44444"))}
def save(key, policy=None, said=1, also=("tree_on_house",), **facts):
    f = {**SAFE, "cannot_sleep_there": "yes", **facts, **cover_answers(policy), "also": list(also)}
    return claims.save(key, f, policy, {"result": decide(f), "form": [], "also": [], "messages": [{"who": "customer", "text": "hi"}] * said})
def get(n): return next(c for c in claims.all_claims() if c["id"] == n)
def item(n, name): return next((i for i in get(n)["items"] if i["item"] == name), None)
def act(n, name, choice, words="", amount=None, who="Sam", **more):
    c, i = get(n), item(n, name)
    return claims.decide_item({"claim": n, "item": name, "choice": choice, "words": words, "amount": amount, "who": who, "version": c["version"],
                               "heard": len(c["messages"]), "last": i and i["last"] and i["last"]["id"], **more})
def refused(text, *a, **k):
    before = len(get(a[0])["history"])
    try: act(*a, **k)
    except ValueError as e: assert text in str(e), e
    else: raise AssertionError(f"allowed: {a} {k}")
    assert len(get(a[0])["history"]) == before

# Approving hotel money: a name, a whole amount, and never more than the policy allows.
a = save("a", P[1]); assert get(a)["state"] == "waiting" and not item(a, "call")
for bad in (None, 0, -5, 3001, 10.5, "500", True): refused("whole amount", a, "hotel", "approve", amount=bad)
refused("name", a, "hotel", "approve", amount=500, who="  ")
refused("reason", a, "hotel", "refuse"); refused("question", a, "hotel", "ask"); refused("Unknown", a, "hotel", "done", "x"); refused("nothing", a, "call", "done", "x")
assert claims.news("a") == []
act(a, "hotel", "approve", "private note", 1200)
assert item(a, "hotel")["state"] == "done" and "$1,200" in claims.news("a")[0]["text"] and "private" not in str(claims.news("a")) and "Sam" not in str(claims.news("a"))
# An old screen cannot decide. A changed decision is added, and the old one stays.
refused("just changed", a, "hotel", "approve", amount=900, last=None); refused("just changed", a, "hotel", "refuse", "no", heard=0)
act(a, "hotel", "refuse", "They have family near"); assert [d["choice"] for d in get(a)["history"]] == ["approve", "refuse"]
act(a, "hotel", "approve", amount=1000)
# The limit is for the whole policy, not for each claim.
b = save("b", P[1]); assert item(b, "hotel")["left"] == 2000
refused("$2,000", b, "hotel", "approve", "more", 2001); refused("write why", b, "hotel", "approve", amount=100)
act(b, "hotel", "approve", "Longer stay", 2000); c = save("c", P[1]); refused("already approved", c, "hotel", "approve", "x", 1)
# A new story: old decisions no longer count, but the money still does.
save("a", P[1], said=2); assert item(a, "hotel")["state"] == "done"
save("a", P[1], said=3, also=("tree_on_house", "mold")); assert "changed" in item(a, "hotel")["news"] and item(c, "hotel")["blocked"]
save("a", P[1], said=4, cannot_sleep_there="no"); assert "does not need a hotel" in str(item(a, "hotel")["careful"])
# Asking the customer: wait, and come back when they answer.
d = save("d", P[2]); act(d, "hotel", "ask", "How many people?"); assert item(d, "hotel")["state"] == "asked" and "How many" in claims.news("d")[0]["text"]
save("d", P[2], said=2); assert item(d, "hotel")["state"] == "waiting" and "answered" in item(d, "hotel")["news"]
# Policies that cannot pay for a hotel. Refusing is still possible.
for n, policy, why, text in (("e", None, "not found", "could not find"), ("f", P[3], "not active", "dates"), ("g", P[4], "no hotel", "no wind cover")):
    x = save(n, policy); refused(why, x, "hotel", "approve", "please", 100); assert any(text in w for w in item(x, "call")["why"])
    act(x, "hotel", "refuse", "Not on the policy")
flood_only = {**P[1], "number": "SD-7", "wind": False}; x = save("h", flood_only); refused("no wind cover", x, "hotel", "approve", "please", 100)
# Unknown cause, or only a part is covered: the person must write why.
x = save("i", P[2], also=()); refused("write why", x, "hotel", "approve", amount=5); act(x, "hotel", "approve", "Wind took the power line", 5)
x = save("j", {**P[2], "number": "SD-8"}, water_feet=3); assert "Only wind" in item(x, "hotel")["careful"][0]
# Danger: call first, no hotel money. After it, a person still checks on them once.
x = save("k", P[1], in_danger="yes"); assert item(x, "call")["why"] == ["They may be in danger now", "Someone is hurt, trapped or in danger"]; assert claims.all_claims()[0]["id"] == x and not item(x, "hotel"); refused("nothing", x, "hotel", "approve", amount=5)
save("k", {**P[1], "number": "SD-9"}); assert "Check on them" in item(x, "call")["why"][0] and item(x, "hotel")
refused("told you", x, "call", "done"); act(x, "call", "done", "All safe"); assert not item(x, "call")
y = save("l", P[1], in_danger="unsure"); assert item(y, "call") and not item(y, "hotel") and claims.all_claims()[0]["id"] == y
# A small claim needs no decision.
x = save("m", P[1], also=("car_damaged",), cannot_sleep_there="no"); assert get(x)["state"] == "done" and not get(x)["items"]
# The quote: exact math, only covered damage, and the deductible taken off once.
L = lambda n, k, c="wind": {"name": n, "amount": k, "cause": c}
q = quote.work_out([L("roof", 200), L("windows", 2), L("floor", 100, "flood"), L("mold", 1, "other")], "visit", P[2])
assert (q["covered"], q["not_covered"], q["pays"]) == (3300, 1400, 800) and [r["covered"] for r in q["rows"]] == [True, True, False, False]
assert "pays $800" in quote.for_customer(q) and "carpet or floor ($600)" in quote.for_customer(q)
low = quote.work_out([L("fence", 10)], "photos", P[1]); assert low["pays"] == 0 and "not more than your deductible" in quote.for_customer(low)
assert quote.work_out([L("tree", 1), L("fence", 3)], "photos", {**P[1], "deductible": 1005})["pays"] == 0
assert quote.work_out([L("floor", 200), L("floor", 100, "flood")], "visit", P[1])["covered"] == 1800
for lines, seen, text in (([], "visit", "at least one"), (None, "visit", "at least one"), ([L("roof", 5)], "", "how you saw"), ([L("roof", 5)], ["visit"], "how you saw"),
                          ([L("roof", 0)], "visit", "whole number"), ([L("roof", 2.5)], "visit", "whole number"), ([L("roof", True)], "visit", "whole number"),
                          ([L("roof", 50001)], "visit", "whole number"), ([L("roof", 5, "")], "visit", "caused"), ([L("roof", 5, [])], "visit", "caused"), ([L("gold", 5)], "visit", "once"),
                          ([L("roof", 5), L("roof", 6)], "visit", "once"), (["roof"], "visit", "once"), ([L(["roof"], 5)], "visit", "once")):
    try: quote.work_out(lines, seen, P[1])
    except ValueError as e: assert text in str(e), (e, text)
    else: raise AssertionError(lines)
assert quote.suggest({"also": ["tree_on_house"], "water_feet": 1}) == ["tree", "walls", "floor", "drying"] and quote.suggest({"water_feet": "unsure"}) == []
# Approving a quote. The person must approve the same number that they saw.
Q = {**P[1], "number": "SD-20"}; x = save("q", Q); ok = {"lines": [L("tree", 2)], "seen": "visit"}
assert item(x, "quote")["suggest"] == ["tree"] and claims.draft_quote({"claim": x, **ok})["pays"] == 800 and not get(x)["history"]
refused("changed", x, "quote", "approve", amount=900, **ok); refused("how you saw", x, "quote", "approve", amount=800, lines=ok["lines"]); refused("reason", x, "quote", "refuse")
assert claims.quote_now("q") is None; act(x, "quote", "approve", "private", 800, **ok)
assert "pays $800" in claims.quote_now("q") and claims.news("q")[0]["text"] == claims.quote_now("q") and "private" not in claims.quote_now("q")
assert item(x, "hotel")["left"] == 3000 and get(x)["history"][0]["quote"]["pays"] == 800
y = save("r", Q); assert "already has a quote" in item(y, "quote")["careful"][0]
refused("Please write why", y, "quote", "approve", amount=800, **ok); act(y, "quote", "approve", "Second storm", 800, **ok)
save("q", Q, also=("tree_on_house", "mold")); assert claims.quote_now("q") is None and "changed" in item(x, "quote")["news"]
for n, policy, facts, why in (("s", None, {}, "not found"), ("t", P[3], {}, "not active"), ("u", P[2], {"destroyed": "yes"}, "destroyed")):
    x = save(n, policy, **facts); refused(why, x, "quote", "approve", "x", 800, **ok)
x = save("v", Q, in_danger="yes"); assert not item(x, "quote")
# A database from before quotes still opens, and keeps its decisions.
old = pathlib.Path(FOLDER.name) / "old.db"; keep = claims.FILE; db = sqlite3.connect(old)
db.executescript("CREATE TABLE decisions (id INTEGER PRIMARY KEY, claim INTEGER, version INTEGER, heard INTEGER, time TEXT, who TEXT, item TEXT, choice TEXT, amount INTEGER, words TEXT);"
                 "INSERT INTO decisions VALUES (1,1,1,1,'t','Sam','hotel','approve',5,'');"); db.close()
claims.FILE = old; db = claims.open_db(); assert dict(db.execute("SELECT * FROM decisions").fetchone())["quote"] is None; db.close(); claims.FILE = keep
# Bad input, and two people who click at the same moment.
for body in ({}, {"item": []}, {"item": "hotel", "choice": "approve", "who": "S", "claim": "1 OR 1=1"}, {"item": "hotel", "choice": "approve", "who": "S", "claim": 9999}):
    try: claims.decide_item(body)
    except ValueError: pass
    else: raise AssertionError(body)
x = save("n", {**P[1], "number": "SD-10"}); seen = {"claim": x, "item": "hotel", "choice": "approve", "words": "", "amount": 100, "who": "S", "version": 1, "heard": 1, "last": None}
done = []
def click():
    try: claims.decide_item(seen); done.append("ok")
    except ValueError: done.append("no")
threads = [threading.Thread(target=click) for _ in range(8)]; [t.start() for t in threads]; [t.join() for t in threads]
assert done.count("ok") == 1 and len(done) == 8, done
# Who to call first. People in danger come before any damage, and the reason is in plain words.
from decision_tree import decide
def u(before=0, **facts):
    facts = {"in_danger": "no", "fire_or_gas": "no", "water_near_electrics": "no", "destroyed": "no", "cannot_sleep_there": "no", "also": [], "wind_covered": "yes", "flood_covered": "yes", **facts}; r = decide(facts)
    return claims.urgent(facts, r, r["result"] == claims.SAFETY or any(m["level"] == claims.SAFETY for m in r["missing"]), before)
assert u(in_danger="yes")[:2] == (1, "Call now") and u(fire_or_gas="yes")[0] == 1 and "gas" in u(fire_or_gas="yes")[2].lower()
assert u(in_danger="unsure")[2] == "We do not know if they are safe" and u(before=1)[0] == 2
assert u(destroyed="yes")[1:] == ("Today", "The house is destroyed") and u(cannot_sleep_there="yes")[0] == 2 and u(also=["fence_or_shed"])[0] == 3
c = lambda id, level, rank=1, hurt=False, damage=0, state="waiting": {"id": id, "state": state, "rank": rank, "urgent": {"level": level, "hurt": hurt, "damage": damage}}
right = [c(9, 1, 5, True), c(3, 1, 5), c(4, 1, 5, damage=90), c(1, 1, 4.5), c(8, 2, 4), c(7, 2, 3, damage=70), c(2, 2, 3, damage=40), c(5, 2, 3, damage=40), c(6, 3), c(10, 1, 5, True, state="asked"), c(11, 1, 5, state="done")]
assert [x["id"] for x in sorted(reversed(right), key=claims.order)] == [x["id"] for x in right]
print("All claim and approval tests pass")

# Who has each family. Two people never get the same one, and nobody can decide on a colleague's family by mistake.
import datetime
claims.FILE = pathlib.Path(FOLDER.name) / "team.db"
one, two, three = save("t1", P[1], in_danger="yes"), save("t2", {**P[1], "number": "SD-31"}), save("t3", {**P[1], "number": "SD-32"}, also=("fence_or_shed",), cannot_sleep_there="no")
def no(text, work, body):
    try: work(body)
    except ValueError as e: assert text in str(e), (e, text)
    else: raise AssertionError((text, body))
no("name", claims.next_family, {"who": "  "}); no("Unknown", claims.take, {"who": "Sam", "claim": 999, "act": "took"}); no("Unknown", claims.take, {"who": "Sam", "claim": one, "act": "eat"})
assert claims.next_family({"who": "Sam"}) == {"claim": one} and claims.next_family({"who": " sam "}) == {"claim": one} and get(one)["holder"]["who"] == "Sam"
assert len(get(one)["taking"]) == 1 and claims.next_family({"who": "Maya"}) == {"claim": two}
no("Sam just took", claims.take, {"who": "Maya", "claim": one, "act": "took", "seen": None}); no("do not have", claims.take, {"who": "Maya", "claim": one, "act": "gave back"})
refused("Sam has this family", one, "call", "done", "They are out", who="Maya") if "who" in refused.__code__.co_varnames else no("Sam has this family", claims.decide_item, {"claim": one, "item": "call", "choice": "done", "words": "x", "who": "Maya"})
c = claims.take({"who": "Maya", "claim": one, "act": "took", "seen": "Sam"}); assert c["holder"]["who"] == "Maya" and [t["who"] for t in c["taking"]] == ["Sam", "Maya"]
claims.take({"who": "Maya", "claim": one, "act": "gave back"}); assert get(one)["holder"] is None and claims.next_family({"who": "Leo"}) == {"claim": one}
me = lambda x, i, **more: {"claim": x, "item": i, "who": "Leo", "words": "They are safe", "version": get(x)["version"], "heard": 1, "last": None, **more}
claims.decide_item(me(one, "call", choice="done")); assert get(one)["holder"] is None and get(one)["state"] == "done" and get(one)["taking"][-1]["act"] == "finished"
no("nothing to do", claims.take, {"who": "Sam", "claim": one, "act": "took"})
# Somebody took a family and did nothing for 15 minutes: it is free again.
db = claims.open_db(); old = (datetime.datetime.now().astimezone() - datetime.timedelta(minutes=16)).isoformat(timespec="seconds"); db.execute("UPDATE taking SET time = ? WHERE claim = ?", (old, two)); db.close()
assert get(two)["holder"] is None and claims.next_family({"who": "Leo"}) == {"claim": two}
# Eight people press at the same moment, and one family is left.
got = []; threads = [threading.Thread(target=lambda n=n: got.append(claims.next_family({"who": f"Person {n}"})["claim"])) for n in range(8)]; [t.start() for t in threads]; [t.join() for t in threads]
assert got.count(three) == 1 and got.count(None) == 7, got
print("Who has each family passes")
