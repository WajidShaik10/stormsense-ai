"""Run: python3 app.py, then open http://localhost:8770"""
import json, os, pathlib, threading, uuid
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
import claims
import customer
from decision_tree import ALSO, MUST_ASK, SAFETY, decide
from graph import build, load, send
import damage
import model
import ontology
import staff
import storm_text
import tracing
from talk import react
import voice

HERE = pathlib.Path(__file__).parent
WATCH = tracing.start()  # Langfuse, if there are keys
GRAPH = build(warm=react)  # the agent. Every chat is saved in stormdesk.db
PORT = int(os.environ.get("PORT") or 8770)
LOCK = threading.Lock()
STAFF_PAGES = {"/desk": "desk.html", "/warn": "warn.html", "/team": "team.html", "/map": "map.html"}
STAFF_READ = ("/claims", "/prices", "/storm-texts", "/me", "/people", "/ontology")
STAFF_WRITE = (*ontology.RUN, "/people")
CUSTOMER_WRITE = ("/customer-new", "/customer-login", "/customer-logout")


LOGOS = {"/logo.svg": "image/svg+xml", "/favicon.ico": "image/x-icon", "/logo.png": "image/png"}  # the small picture on the browser tab
PICTURES = {f"/photo/{p.name}": p for p in (HERE / "photo").glob("*") if p.suffix in (".jpg", ".webp") and p.stem != "original"}


def with_damage(story):
    """Adds the damage meter to a chat answer or a claim."""
    return {**story, "damage": damage.of_form(story["form"], story["also"])}


def rules(facts):
    return {**decide(facts), "damage": damage.score(facts)}


class Page(BaseHTTPRequestHandler):
    def send(self, code, body, kind="application/json", keep="no-store", more=()):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", keep)  # no-store: always show the newest version
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")  # no other site can hide our buttons inside its page
        self.send_header("Referrer-Policy", "same-origin")
        for name, value in more:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def ticket(self, name="storm_staff"):
        try:
            found = SimpleCookie(self.headers.get("Cookie", "")).get(name)
        except CookieError:
            return ""
        return found.value if found else ""

    def customer(self):
        """The signed in customer, or None. A staff ticket does not work here, and a customer ticket does not work for staff."""
        return customer.who_is(self.ticket("storm_customer"))

    def give(self, ticket, name="storm_staff", hours=staff.HOURS):
        """The browser keeps the ticket where no page script can read it, and never sends it from another site."""
        age = hours * 3600 if ticket else 0
        return [("Set-Cookie", f"{name}={ticket}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}")]

    def do_GET(self):
        me = None
        if self.path in STAFF_PAGES or self.path in STAFF_READ:
            me = staff.who_is(self.ticket())
            if not me and self.path in STAFF_PAGES:
                return self.send(302, b"", "text/html", more=[("Location", "/login?to=" + self.path[1:])])
            if not me:
                return self.send(401, {"error": "Please sign in."})
        if self.path == "/me":
            self.send(200, me)
        elif self.path == "/ontology":
            self.send(200, ontology.view())
        elif self.path == "/people":
            try:
                self.send(200, staff.team(me))
            except staff.NotAllowed as error:
                self.send(403, {"error": str(error)})
        elif self.path in STAFF_PAGES:
            self.send(200, (HERE / STAFF_PAGES[self.path]).read_bytes(), "text/html")
        elif self.path == "/login" or self.path.startswith("/login?"):
            self.send(200, (HERE / "login.html").read_bytes(), "text/html")
        elif self.path == "/my":
            if not self.customer():
                return self.send(302, b"", "text/html", more=[("Location", "/login")])
            self.send(200, (HERE / "my.html").read_bytes(), "text/html")
        elif self.path == "/my-claims":
            me = self.customer()
            self.send(200, customer.my_claims(me)) if me else self.send(401, {"error": "Please sign in."})
        elif self.path == "/first":
            self.send(200, {"first": staff.is_new()})
        elif self.path == "/privacy":
            self.send(200, (HERE / "privacy.html").read_bytes(), "text/html")
        elif self.path in ("/", "/rules"):
            self.send(200, (HERE / "page.html").read_bytes(), "text/html")
        elif self.path == "/chat":
            self.send(200, (HERE / "chat.html").read_bytes(), "text/html")
        elif self.path == "/call":
            self.send(200, (HERE / "call.html").read_bytes(), "text/html")
        elif self.path == "/storm-texts":
            self.send(200, storm_text.overview())
        elif self.path.removesuffix("?v=2") in LOGOS:
            name = self.path.removesuffix("?v=2")
            self.send(200, (HERE / name[1:]).read_bytes(), LOGOS[name], "max-age=600")
        elif self.path == "/style.css":
            self.send(200, (HERE / "style.css").read_bytes(), "text/css")
        elif self.path == "/storm.js":
            self.send(200, (HERE / "storm.js").read_bytes(), "text/javascript")
        elif self.path == "/house.js":
            self.send(200, (HERE / "house.js").read_bytes(), "text/javascript")
        elif self.path in PICTURES:
            self.send(200, PICTURES[self.path].read_bytes(), "image/webp" if self.path.endswith("webp") else "image/jpeg", "max-age=600")
        elif self.path == "/prices":
            self.send(200, claims.PRICE_LIST)
        elif self.path == "/claims":
            self.send(200, [with_damage(c) for c in claims.all_claims()])
        elif self.path.startswith("/news?"):
            self.send(200, claims.news(parse_qs(urlsplit(self.path).query).get("chat", [""])[0]))
        elif self.path == "/ai":
            self.send(200, model.about())
        elif self.path == "/data":
            self.send(200, {"families": json.loads((HERE / "families.json").read_text()), "must_ask": MUST_ASK,
                            "also": {name: [a[0], a[1]] for name, a in ALSO.items()}})
        else:
            self.send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path == "/listen" and self.headers.get("Content-Type") == "audio/wav":
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 1_000_000:  # about 30 seconds
                    raise ValueError("That was too long. Please say it in shorter parts.")
                return self.send(200, voice.hear(self.rfile.read(size)))
            except ValueError as error:
                self.close_connection = True
                return self.send(400, {"error": str(error)})
        if self.path not in ("/decide", "/chat-message", "/speak", "/login", "/logout", "/first", *CUSTOMER_WRITE, *STAFF_WRITE) or self.headers.get("Content-Type") != "application/json":
            return self.send(400, {"error": "Bad request"})
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            facts = json.loads(self.rfile.read(size))
            if not isinstance(facts, dict):
                raise ValueError("Send the facts as a list of names and answers")
            if self.path in ("/login", "/first"):
                ticket = (staff.first if self.path == "/first" else staff.sign_in)(facts.get("name"), facts.get("password"))
                return self.send(200, staff.who_is(ticket), more=self.give(ticket))
            if self.path == "/logout":
                staff.sign_out(self.ticket())
                return self.send(200, {}, more=self.give(""))
            if self.path in CUSTOMER_WRITE:
                old = self.ticket("storm_customer")
                ticket = {"/customer-new": customer.new, "/customer-login": customer.sign_in}.get(self.path, lambda _: "")(facts)
                customer.sign_out(old)
                return self.send(200, {}, more=self.give(ticket, "storm_customer", customer.HOURS))
            if self.path in STAFF_WRITE:
                me = staff.who_is(self.ticket())
                if not me:
                    return self.send(401, {"error": "Please sign in again. Your time was up."})
                if self.path == "/people":
                    return self.send(200, staff.change_team(me, facts))
                facts["who"] = me["name"]  # never the name that the page sends
            if self.path == "/speak":
                return self.send(200, voice.speak(str(facts.get("text", ""))), "audio/wav")
            if self.path == "/chat-message" and facts.get("live") is True:
                return self.live(facts)
            work = {"/decide": rules, "/chat-message": self.answer, **ontology.RUN}[self.path]
            self.send(200, work(facts))
        except ValueError as error:
            self.send(403 if isinstance(error, staff.NotAllowed) else 400, {"error": str(error)})

    def live(self, body):
        """The same answer, but every step is sent to the page when it happens. One line of JSON per step."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        def tell(data):
            try:
                self.wfile.write(json.dumps(data).encode() + b"\n")
                self.wfile.flush()
            except OSError:  # the page was closed. The agent still finishes and saves
                pass
        try:
            tell({"answer": self.answer(body, tell)})
        except ValueError as error:
            tell({"error": str(error)})
        except Exception as error:
            print(f"A message failed: {type(error).__name__}", flush=True)
            tell({"error": "Something went wrong. Please send that again."})

    def answer(self, body, tell=None):
        """A chat answer. On the phone, it also has the words to speak."""
        reply = with_damage(self.talk(body, tell))
        if body.get("live") and reply.get("warm"):  # the page said the first words already
            return {**reply, "speech": voice.parts(reply["say"].removeprefix(reply["warm"]).strip())} if body.get("phone") else reply
        return {**reply, "speech": voice.parts(reply["say"])} if body.get("phone") else reply

    def talk(self, body, tell=None):
        with LOCK:  # one message at a time, because one model runs on this computer
            if "id" not in body:
                key = ("call-" if body.get("phone") else "") + uuid.uuid4().hex
                if body.get("phone"):
                    threading.Thread(target=voice.warm_up, daemon=True).start()
                me = self.customer()  # signed in: the agent knows the policy already
                return {"id": key, **send(GRAPH, key, f"{me['number']} {me['zip']}" if me else "", WATCH)["answer"]}
            key = str(body["id"])
            saved = load(GRAPH, key)
            if not saved:
                raise ValueError("I cannot find this chat. Please start a new one.")
            if body.get("open") is True:  # the page was reloaded: show the old chat again
                return {"id": key, "messages": saved["messages"], **saved["answer"]}
            if not isinstance(body.get("text"), str):
                raise ValueError("Send a text message")
            text = body["text"]
            if body.get("voice") is True:
                stage, result = saved["chat"]["stage"], saved["answer"]["result"]
                if stage == "done" and result["result"] != SAFETY and voice.is_goodbye(text):
                    return {**saved["answer"], "say": voice.BYE, "bye": True}
                if stage == "done" and not saved["answer"]["policy"] and voice.has_digits(text):
                    stage = "policy"  # they give the policy after all
                text = voice.clean(text, stage)
            return send(GRAPH, key, text, WATCH, tell)["answer"]

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    print(f"Ready. Open http://localhost:{PORT}/chat", flush=True)
    server.serve_forever()
