"""Tests the online version: private copies, the ready logins, and what an attacker may try. Run: python3 test_online.py"""
import base64, io, json, os, re, sqlite3, threading
os.environ["STORM_AI"] = "local"
import build_online, claims, online
from agent import Chat
online.local.GRAPH = online.local.build(lambda message, question=None: {"question": "none", "facts": [{"words": "tree hit the roof", "fact": "tree_on_house", "answer": "yes"}] if "tree hit" in message else []})

def raw(body, method="POST", kind="application/json", **more):
    data = body if isinstance(body, bytes) else json.dumps(body).encode(); got = []
    out = online.app({"REQUEST_METHOD": method, "CONTENT_TYPE": kind, "CONTENT_LENGTH": str(len(data)), "HTTP_HOST": "x.test", "REMOTE_ADDR": "1.1.1.1", "wsgi.input": io.BytesIO(data), **more}, lambda code, head: got.append(code))
    return int(got[0][:3]), b"".join(out)

class Person:
    """A visitor with an own browser."""
    def __init__(self): self.state, self.lines = "", []
    def ask(self, path, body=None):
        code, out = raw({"path": path, "method": "GET" if body is None else "POST", "body": body, "state": self.state}); assert code == 200, out
        *self.lines, last = [json.loads(x) for x in out.splitlines()]; end = last["end"]; self.sent = "state" in end
        self.state = end.get("state") or self.state
        return end["status"], json.loads(end["body"]) if end["body"] else None

# A new visitor finds six families that wrote a few minutes ago, but must sign in first.
a = Person(); assert a.ask("/claims")[0] == 401 and a.ask("/my-claims")[0] == 401 and a.ask("/first") == (200, {"first": False})
code, me = a.ask("/login", {"name": " Staff@StormSense.example ", "password": online.STAFF["password"]}); assert code == 200 and me == {"name": "Sam Reed", "manager": True}
assert a.ask("/login", {"name": online.STAFF["email"], "password": "wrong password"})[0] == 400
code, list_a = a.ask("/claims"); assert code == 200 and len(list_a) == 6 and not a.sent and list_a[0]["result"]["result"] == "Safety first"
age = claims.datetime.datetime.now().astimezone() - claims.datetime.datetime.fromisoformat(max(c["created"] for c in list_a)); assert 230 < age.total_seconds() < 260, age
start = sqlite3.connect(":memory:"); start.deserialize(online.fresh()); now = claims.datetime.datetime.now().astimezone()
for table, column in online.TIMES: assert all(claims.datetime.datetime.fromisoformat(t) < now for (t,) in start.execute(f"SELECT {column} FROM {table}")), table
assert start.execute("SELECT count(*) FROM decisions JOIN claims ON claims.id = decisions.claim WHERE julianday(decisions.time) < julianday(claims.created)").fetchone() == (0,)
for path in ("/storm-texts", "/people", "/ontology", "/prices", "/data", "/me"): assert a.ask(path)[0] == 200, path
taken = a.ask("/next", {})[1]["claim"]; assert next(c for c in a.ask("/claims")[1] if c["id"] == taken)["holder"]["who"] == "Sam Reed"

# The same login in another browser shows nothing of the first one.
b = Person(); b.ask("/login", {"name": online.STAFF["email"], "password": online.STAFF["password"]}); assert all(c["holder"] is None for c in b.ask("/claims")[1])

# A whole chat, live. The claim shows up on this visitor's staff page only.
code, r = a.ask("/chat-message", {}); chat = r["id"]; assert code == 200 and "tell me what happened" in r["say"]
def say(who, text): assert who.ask("/chat-message", {"id": chat, "text": text, "live": True})[0] == 200; return who.lines[-1]["answer"]
r = say(a, "a tree hit the roof"); assert any(x.get("step") == "read" for x in a.lines) and r["form"]
for _ in range(9):
    if r["done"]: break
    r = say(a, "SD-1002 22222" if "policy number" in r["say"] else "yes" if "this right" in r["say"] else "no")
assert r["claim"] == 7 and len(a.ask("/claims")[1]) == 7 and len(b.ask("/claims")[1]) == 6
b.ask("/chat-message", {"id": chat, "text": "hi", "live": True}); assert "cannot find this chat" in b.lines[-1].get("error", "")
assert a.ask("/chat-message", {"id": chat, "open": True})[1]["messages"][1]["text"] == "a tree hit the roof"

# The customer login sees one family, with good news, and no staff names.
c = Person(); assert c.ask("/customer-login", {k: online.CUSTOMER[k] for k in ("number", "password")})[0] == 200
code, mine = c.ask("/my-claims"); assert code == 200 and len(mine["claims"]) == 1 and "$1,200" in mine["claims"][0]["news"][0]["text"] and "Sam" not in json.dumps(mine) and c.ask("/claims")[0] == 401
assert c.ask("/customer-logout", {})[0] == 200 and c.ask("/my-claims")[0] == 401

# A changed copy is never opened. The visitor simply starts new.
good = base64.b64decode(a.state)
for bad in ("x", "", base64.b64encode(good[:-1] + bytes([good[-1] ^ 1])).decode(), base64.b64encode(bytes(32) + good[32:]).decode(), 5, ["x"]):
    thief = Person(); thief.state = bad; assert thief.ask("/claims")[0] == 401 and thief.sent, str(bad)[:20]
# Only the app's own addresses, only from the own website.
for path in ("/speak", "/listen", "/first", "/../ai.env", "/style.css", None, 7): assert Person().ask(path, {})[0] == 404, path
assert raw({}, method="GET")[0] == 400 and raw({}, kind="text/plain")[0] == 400 and raw(b"[1]")[0] == 400 and raw(b"{")[0] == 400
assert raw({"path": "/ai", "method": "GET"}, HTTP_ORIGIN="https://bad.test")[0] == 400 and raw({"path": "/ai", "method": "GET"}, HTTP_ORIGIN="https://x.test")[0] == 200
assert raw({}, CONTENT_LENGTH="9999999")[0] == 413

# Many visitors at the same moment do not mix.
def many(n, out):
    p = Person(); p.ask("/login", {"name": "Sam Reed", "password": online.STAFF["password"]}); p.ask("/people", {"act": "add", "name": f"Helper {n}", "password": "long enough 1"})
    out[n] = [x["name"] for x in p.ask("/people")[1]["people"]]
out = {}; jobs = [threading.Thread(target=many, args=(n, out)) for n in range(8)]; [j.start() for j in jobs]; [j.join() for j in jobs]
assert out == {n: ["Sam Reed", f"Helper {n}"] for n in range(8)}, out
# One address cannot send messages without end.
online._seen.clear(); p = Person(); chat = p.ask("/chat-message", {})[1]["id"]
codes = [online.too_many("9.9.9.9") for _ in range(online.MESSAGES + 1)]; assert not any(codes[:-1]) and codes[-1] and not online.too_many("8.8.8.8")

# The pages: the logins on the login page are the real ones, and the start file has only made-up people.
js = (online.HERE / "online.js").read_text(); assert all(x in js for x in (online.STAFF["email"], online.STAFF["password"], online.CUSTOMER["number"], online.CUSTOMER["password"]))
known = re.search(r"API=/(.+?)/;", js)[1].replace("\\/", "/"); assert all(re.match(known, p) for p in online.GET + online.POST) and not re.match(known, "/photo/house.jpg") and not re.match(known, "/api")
build_online.main(); assert {p.name for p in build_online.OUT.glob("*.html")} == {"index.html", *(n + ".html" for n in build_online.PAGES.values())}
db = sqlite3.connect(online.START); assert not db.execute("SELECT 1 FROM signed_in UNION SELECT 1 FROM customer_signed_in").fetchone()
print(f"All online tests pass. One copy is {len(a.state) // 1000} KB")
