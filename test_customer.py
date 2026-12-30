"""Tests the customer sign in, on a database that is thrown away. Run: python3 test_customer.py"""
import http.client, json, os, pathlib, tempfile, threading, time
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"], os.environ["STORM_AI"] = str(pathlib.Path(FOLDER.name) / "test.db"), "local"
import app, claims, customer, staff
from decision_tree import decide
from mcp_client import ToolDown
from policy_tool import cover_answers, find_policy

server = app.ThreadingHTTPServer(("127.0.0.1", 0), app.Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
def ask(path, body=None, ticket="", kind="application/json", name="storm_customer"):
    c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"Content-Type": kind, "Cookie": f"{name}={ticket}"})
    r = c.getresponse(); raw = r.read(); cookie = r.getheader("Set-Cookie") or ""; c.close()
    return r.status, (json.loads(raw) if raw[:1] in b"[{" and raw else raw), cookie, r
def ticket_of(cookie): return cookie.split("=", 1)[1].split(";")[0]
def sign_in(number, password): return ask("/customer-login", {"number": number, "password": password})
A, B = "made up words 1", "made up words 2"

# Without a sign in: the chat is open, my claims are not.
assert ask("/my")[0] == 302 and ask("/my")[3].getheader("Location") == "/login" and ask("/my-claims")[0] == 401 == ask("/my-claims", ticket="wrong")[0]
assert "what is your policy number" in ask("/chat-message", {})[1]["say"]

# An account needs a policy number and ZIP code that belong together, and a good password.
for bad in ({}, {"number": "SD-1001"}, {"number": "SD-1001", "zip": "1111"}, {"number": ["x"], "zip": "11111"}): assert ask("/customer-new", {"password": A, **bad})[0] == 400, bad
assert ask("/customer-new", {"number": "SD-1001", "zip": "11111", "password": "short"})[0] == 400
wrong = [ask("/customer-new", {"number": n, "zip": z, "password": A})[1]["error"] for n, z in (("SD-1001", "22222"), ("SD-9999", "11111"))]
assert wrong == [customer.NO_MATCH] * 2
code, _, cookie, _ = ask("/customer-new", {"number": "sd 1001", "zip": "11111", "password": A}); ana = ticket_of(cookie)
assert code == 200 and cookie.startswith("storm_customer=") and "HttpOnly" in cookie and "SameSite=Strict" in cookie
assert "already" in ask("/customer-new", {"number": "SD-1001", "zip": "11111", "password": B})[1]["error"] and sign_in("SD-1001", B)[0] == 400
ben = ticket_of(ask("/customer-new", {"number": "SD-1002", "zip": "22222", "password": B})[2])
raw = b"".join(p.read_bytes() for p in pathlib.Path(FOLDER.name).glob("test.db*")); assert A.encode() not in raw and ana.encode() not in raw

# Every customer sees only the own claims. Nothing in the request can change that.
def claim(chat, number, zip_code):
    f = {"in_danger": "no", "fire_or_gas": "no", "water_near_electrics": "no", "power_out": "yes", "destroyed": "no", "needs_power_for_medical": "no", "water_feet": 0, "cannot_sleep_there": "yes", "also": ["tree_on_house"]}
    p = find_policy(number, zip_code) if number else None; f.update(cover_answers(p))
    form = [{"question": "Is the power out?", "answer": "yes", "proof": "dark"}, {"question": "How deep is the water, in feet?", "answer": "3", "proof": ""}, {"question": "Is it destroyed?", "answer": "not said", "proof": ""}]
    return claims.save(chat, f, p, {"result": decide(f), "form": form, "also": [{"problem": "A tree fell", "proof": "tree"}], "messages": [{"who": "customer", "text": "secret of " + chat}]})
a, b, nobody = claim("chat-ana", "SD-1001", "11111"), claim("chat-ben", "SD-1002", "22222"), claim("chat-none", None, None)
mine = ask("/my-claims", ticket=ana)[1]
assert [c["id"] for c in mine["claims"]] == [a] and mine["policy"]["name"] == "Ana Rivera" and [c["id"] for c in ask("/my-claims", ticket=ben)[1]["claims"]] == [b]
assert ask("/my-claims?number=SD-1002", ticket=ana)[0] == 404 and mine["claims"][0]["said"] == [{"question": "Is the power out?", "answer": "Yes"}, {"question": "How deep is the water, in feet?", "answer": "3 feet"}]

# Customer tickets do not open staff pages, and staff tickets do not open customer pages.
maya = ticket_of(ask("/first", {"name": "Maya", "password": A})[2])
for path in ("/claims", "/people", "/ontology", "/storm-texts", "/me"):
    assert ask(path, ticket=ana)[0] == 401 == ask(path, ticket=ana, name="storm_staff")[0], path
assert ask("/approve", {"claim": a}, ana)[0] == 401 == ask("/approve", {"claim": a}, ana, name="storm_staff")[0]
assert ask("/my-claims", ticket=maya)[0] == 401 == ask("/my-claims", ticket=maya, name="storm_staff")[0]

# A person decides: the customer sees the answer, but no staff name and no private note.
def decide_as_maya(item, choice, words, amount=None):
    c = next(c for c in ask("/claims", ticket=maya, name="storm_staff")[1] if c["id"] == a); last = next(i for i in c["items"] if i["item"] == item)["last"]
    r = ask("/approve", {"claim": a, "item": item, "choice": choice, "words": words, "amount": amount, "version": c["version"], "heard": 1, "last": last and last["id"]}, maya, name="storm_staff"); assert r[0] == 200, r[1]
assert mine["claims"][0]["status"]["kind"] == "waiting"
decide_as_maya("hotel", "approve", "PRIVATE NOTE", 500); decide_as_maya("quote", "ask", "Can you send a photo?")
now = ask("/my-claims", ticket=ana)[1]["claims"][0]; text = json.dumps(ask("/my-claims", ticket=ana)[1])
assert now["status"]["kind"] == "asked" and "$500" in now["news"][0]["text"] and "Can you send a photo?" in now["news"][1]["text"]
assert not [x for x in ("Maya", "PRIVATE", "holder", "urgent", "careful", "facts", "secret of") if x in text] and ask("/my-claims", ticket=ben)[1]["claims"][0]["news"] == []
assert set(now) == {"id", "chat", "created", "phone", "status", "said", "problems", "news"}

# Signed in, the agent knows the policy already, and still says 911 first. The claim then belongs to this policy.
r = ask("/chat-message", {}, ana)[1]
assert r["policy"]["number"] == "SD-1001" and r["say"].startswith("Hi Ana") and "911" in r["say"] and "policy number" not in r["say"] and r["buttons"] == [] and r["wants"] is None
again = ask("/chat-message", {"id": r["id"], "open": True}, ana)[1]; assert len(again["messages"]) == 1 and again["policy"]["number"] == "SD-1001"
assert ask("/chat-message", {}, maya, name="storm_staff")[1]["policy"] is None
real = customer.find_policy
def down(*_): raise ToolDown("off")
customer.find_policy = down; assert "chat" in ask("/customer-new", {"number": "SD-1004", "zip": "44444", "password": A})[1]["error"] and len(ask("/my-claims", ticket=ana)[1]["claims"]) == 1; customer.find_policy = real

# Too many wrong tries: a rest. The staff sign in is not touched. ZIP codes cannot be guessed either.
staff._wrong.clear(); got = []; many = [threading.Thread(target=lambda: got.append(sign_in("SD-1002", "wrong words")[1]["error"])) for _ in range(12)]
[t.start() for t in many]; [t.join() for t in many]; assert got.count(customer.WRONG) == staff.TRIES and "Too many" in sign_in("SD-1002", B)[1]["error"]
guess = [ask("/customer-new", {"number": "SD-1004", "zip": z, "password": A})[1]["error"] for z in ("00001", "00002", "00003", "00004", "00005", "44444")]; assert "Too many" in guess[-1], guess
assert sign_in("SD-9999", A)[1]["error"] == customer.WRONG and ask("/login", {"name": "Maya", "password": A})[0] == 200
assert ask("/customer-login", {"number": "SD-1001", "password": A}, kind="text/plain")[0] == 400  # what another website could send

# A sign in ends after two hours, and when they sign out.
t = time.time; time.time = lambda: t() + customer.HOURS * 3600 + 5; late = customer.who_is(ana); time.time = t; assert late is None and customer.who_is(ana)
assert "Max-Age=0" in ask("/customer-logout", {}, ana)[2] and ask("/my-claims", ticket=ana)[0] == 401 and sign_in("1001", A)[0] == 200
server.shutdown(); print("Customer sign in: all good")
