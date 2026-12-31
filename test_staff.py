"""Tests the staff sign in, on a database that is thrown away. Run: python3 test_staff.py"""
import http.client, json, os, pathlib, tempfile, threading, time
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"], os.environ["STORM_AI"] = str(pathlib.Path(FOLDER.name) / "test.db"), "local"
import app, claims, staff
from decision_tree import decide
from policy_tool import cover_answers, find_policy

server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
def ask(path, body=None, ticket="", kind="application/json"):
    c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Content-Type": kind, "Cookie": f"storm_staff={ticket}"})
    r = c.getresponse(); raw = r.read(); cookie = r.getheader("Set-Cookie") or ""; c.close()
    return r.status, (json.loads(raw) if raw[:1] in b"[{" and raw else raw), cookie, r
def ticket_of(cookie): return cookie.split("storm_staff=")[1].split(";")[0]
A, B = "made up words 1", "made up words 2"

# Without a sign in: the public pages work, and nothing about a customer comes out.
for path in ("/", "/chat", "/call", "/login", "/privacy", "/ai", "/data", "/first", "/logo.svg", "/logo.svg?v=2", "/favicon.ico?v=2", "/logo.png?v=2"): assert ask(path)[0] == 200, path
for path in ("/desk", "/warn", "/team", "/map"): s = ask(path); assert s[0] == 302 and s[3].getheader("Location").startswith("/login"), path
for path in ("/claims", "/prices", "/storm-texts", "/me", "/people", "/ontology"): assert ask(path)[0] == 401 and ask(path, ticket="wrong")[0] == 401, path
for path in ("/approve", "/quote", "/take", "/next", "/storm-texts", "/people"): assert ask(path, {"who": "Maya"})[0] == 401, path
for path in ("/claims?x", "/claims/", "/staff.py", "/stormdesk.db", "/ai.env", "/photo/../ai.env"): assert ask(path)[0] == 404, path

# The first account works once. Weak passwords do not.
assert ask("/first")[1] == {"first": True}
for name, bad in (("", A), ("Maya", "short"), ("Maya", None), ("Maya Lopez", "maya lopez1"), ("Maya", "x" * 201)): assert ask("/first", {"name": name, "password": bad})[0] == 400, bad
code, me, cookie, _ = ask("/first", {"name": " Maya ", "password": A}); maya = ticket_of(cookie)
assert code == 200 and me == {"name": "Maya", "manager": True} and "HttpOnly" in cookie and "SameSite=Strict" in cookie
assert ask("/first", {"name": "Eve", "password": A})[0] == 400 and ask("/first")[1] == {"first": False}
assert ask("/desk", ticket=maya)[0] == 200 and ask("/claims", ticket=maya)[1] == [] and ask("/me", ticket=maya)[1]["name"] == "Maya"

# The database has no password and no usable ticket.
raw = b"".join(p.read_bytes() for p in pathlib.Path(FOLDER.name).glob("test.db*")); assert A.encode() not in raw and maya.encode() not in raw

# Only the manager adds people.
assert ask("/people", {"act": "add", "name": "Sam", "password": B}, maya)[0] == 200
assert ask("/people", {"act": "add", "name": "sam", "password": B}, maya)[0] == 400 and ask("/people", {"act": "off", "name": "Maya"}, maya)[0] == 400
sam = ticket_of(ask("/login", {"name": "SAM", "password": B})[2])
assert ask("/people", ticket=sam)[0] == 403 and ask("/people", {"act": "add", "name": "Eve", "password": A}, sam)[0] == 403

# Nobody can use another name: the page says Maya, but Sam is signed in.
f = {"in_danger": "no", "fire_or_gas": "no", "water_near_electrics": "no", "power_out": "yes", "destroyed": "no", "needs_power_for_medical": "no", "water_feet": 0, "cannot_sleep_there": "yes", "also": ["tree_on_house"]}
p = find_policy("SD-1001", "11111"); f.update(cover_answers(p)); n = claims.save("a", f, p, {"result": decide(f), "form": [], "also": [], "messages": [{"who": "customer", "text": "hi"}]})
assert ask("/next", {"who": "Maya"}, sam)[1]["claim"] == n
c = ask("/claims", ticket=maya)[1][0]; assert c["holder"]["who"] == "Sam"
order = {"claim": n, "item": "hotel", "choice": "approve", "words": "", "amount": 500, "who": "Sam", "version": c["version"], "heard": 1, "last": None}
assert "Sam has this family" in ask("/approve", order, maya)[1]["error"] and ask("/approve", {**order, "who": "Maya"}, sam)[0] == 200
assert ask("/claims", ticket=maya)[1][0]["history"][0]["who"] == "Sam"
texts = next(z for z in ask("/storm-texts", ticket=sam)[1]["zips"] if z["gets"])
sent = ask("/storm-texts", {"zip": texts["zip"], "who": "Maya", "seen": [g["number"] for g in texts["gets"]], "words": texts["words"]}, sam); assert sent[1]["sent"][0]["who"] == "Sam"
assert ask("/next", {}, sam, kind="text/plain")[0] == 400  # what another website could send

# The map shows the same claim, with the right links. Staff can only do what the map lists.
m = ask("/ontology", ticket=sam)[1]; around = m["claims"][0]; L = {(x["start"].split()[0], x["words"], x["end"].split()[0]) for x in around["links"]}
assert around["title"] == "Ana Rivera" and L <= {(x["start"], x["words"], x["end"]) for x in m["links"]} and {("Claim", "is for", "Policy"), ("Staff", "makes", "Decision"), ("Decision", "belongs to", "Claim")} <= L, L
ids = {t["id"] for t in around["things"]}; assert all(x["start"] in ids and x["end"] in ids for x in around["links"]) and any("$500" in t["facts"] for t in around["things"])

# A new password, or a turned off account, ends the old sign in at once.
ask("/people", {"act": "password", "name": "Sam", "password": A}, maya); assert ask("/claims", ticket=sam)[0] == 401 and ask("/login", {"name": "Sam", "password": B})[0] == 400
sam = ticket_of(ask("/login", {"name": "Sam", "password": A})[2]); ask("/people", {"act": "off", "name": "Sam"}, maya)
assert ask("/claims", ticket=sam)[0] == 401 and ask("/login", {"name": "Sam", "password": A})[1]["error"] == staff.WRONG == ask("/login", {"name": "Nobody", "password": A})[1]["error"]

# Too many wrong tries: a rest, also for the right password. Many at the same moment do not help.
got = []; many = [threading.Thread(target=lambda: got.append(ask("/login", {"name": "Maya", "password": "wrong words"})[1]["error"])) for _ in range(20)]
[t.start() for t in many]; [t.join() for t in many]; assert got.count(staff.WRONG) == staff.TRIES, got
assert "Too many" in ask("/login", {"name": "Maya", "password": A})[1]["error"]
staff._wrong[(None, "maya")] = (staff.TRIES, time.time() - staff.REST - 1); assert ask("/login", {"name": "Maya", "password": A})[0] == 200

# A sign in ends after one shift, and when they sign out.
real = time.time; time.time = lambda: real() + staff.HOURS * 3600 + 5; late = staff.who_is(maya); time.time = real; assert late is None and staff.who_is(maya)
assert "Max-Age=0" in ask("/logout", {}, maya)[2] and ask("/claims", ticket=maya)[0] == 401
acts = [x["act"] for x in staff.team({"manager": True})["log"]]; assert "signed out" in acts and "added Sam" in acts
server.shutdown(); print("Staff sign in: all good")
