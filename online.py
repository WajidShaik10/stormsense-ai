"""StormSense AI on the internet. The same app as app.py, but every visitor gets an own private copy.

There is no shared database online. The visitor's browser keeps the whole copy (packed and signed), and sends it with every request.
The server opens it in a temporary file, does the work, sends it back and forgets it. So:
- many people can use the same staff login, and nobody sees what another person wrote
- nothing is lost when the server sleeps, and "Start over" in the browser deletes everything
The signature proves that the copy came from here. A changed copy is never opened.

Try it on this computer: python build_online.py && python online.py, then open http://localhost:8780
"""
import base64
import contextlib
import datetime
import hashlib
import hmac
import io
import json
import mimetypes
import os
import pathlib
import queue
import secrets
import sqlite3
import tempfile
import threading
import time
import zlib
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

import app as local
import claims
import model

HERE = pathlib.Path(__file__).parent
START = HERE / "start.db"  # made-up families and two ready logins. See make_start.py
# These logins are public on purpose. They only open the visitor's own copy.
STAFF = {"email": "staff@stormsense.example", "name": "Sam Reed", "password": "hurricane-desk-27"}
CUSTOMER = {"number": "SD-1001", "zip": "11111", "password": "hurricane-home-27"}

GET = ("/me", "/claims", "/prices", "/storm-texts", "/people", "/ontology", "/my-claims", "/first", "/ai", "/data", "/news")
POST = ("/decide", "/chat-message", "/login", "/logout", *local.CUSTOMER_WRITE, *local.STAFF_WRITE)
BIGGEST, BIGGEST_COPY = 4_000_000, 20_000_000  # what comes in, and the unpacked copy
MESSAGES, WINDOW = 40, 600  # chat messages from one address in 10 minutes
AGE = 4  # the newest family in a new copy wrote 4 minutes ago
TIMES = (("claims", "created"), ("decisions", "time"), ("taking", "time"), ("chats", "time"), ("staff_log", "time"), ("storm_texts", "time"))

SECRET = hashlib.sha256(b"stormsense copy v1" + (model.KEY.encode() or secrets.token_bytes(32))).digest()
local.LOCK = contextlib.nullcontext()  # every visitor has an own copy, so nobody waits for somebody else
local.voice.warm_up = lambda: None     # online, the browser listens and speaks
_seen, _seen_lock = {}, threading.Lock()


class TooBig(ValueError):
    pass


def pack(db, jar):
    """The copy as text: a signature, then the packed logins and database."""
    head = json.dumps(jar).encode()
    body = zlib.compress(len(head).to_bytes(4, "big") + head + db, 6)
    return base64.b64encode(hmac.digest(SECRET, body, "sha256") + body).decode()


def unpack(text):
    """Returns (database, logins), or None if this did not come from us."""
    try:
        raw = base64.b64decode(text, validate=True)
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(hmac.digest(SECRET, raw[32:], "sha256"), raw[:32]):
        return None
    opener = zlib.decompressobj()
    data = opener.decompress(raw[32:], BIGGEST_COPY)
    if opener.unconsumed_tail:
        return None
    size = int.from_bytes(data[:4], "big")
    return data[4 + size:], json.loads(data[4:4 + size])


def fresh():
    """A new copy. The times move, so the families called a few minutes ago."""
    db = sqlite3.connect(":memory:")
    db.deserialize(START.read_bytes())
    now = datetime.datetime.now().astimezone()
    newest = datetime.datetime.fromisoformat(db.execute("SELECT max(created) FROM claims").fetchone()[0])
    later = now - datetime.timedelta(minutes=AGE) - newest
    last = now - datetime.timedelta(minutes=AGE / 2)  # nothing may happen in the future
    move = lambda t: min(datetime.datetime.fromisoformat(t) + later, last).astimezone(now.tzinfo).isoformat(timespec="seconds")
    db.create_function("move", 1, move)
    for table, column in TIMES:
        db.execute(f"UPDATE {table} SET {column} = move({column})")
    db.commit()
    return db.serialize()


class Visit(local.Page):
    """One request to the app, without a network connection of its own."""

    def __init__(self, method, path, body, jar, tell):
        raw = json.dumps(body).encode()
        self.path, self.command, self.jar, self.status, self.answer_text = path, method, jar, 200, ""
        self.headers = {"Content-Type": "application/json", "Content-Length": str(len(raw)), "Cookie": "; ".join(f"{k}={v}" for k, v in jar.items())}
        self.rfile, self.wfile = io.BytesIO(raw), Lines(tell)

    def send(self, code, body, kind="application/json", keep="no-store", more=()):
        self.status, self.answer_text = code, body.decode() if isinstance(body, bytes) else json.dumps(body)
        for name, value in more:
            if name == "Set-Cookie":
                for key, cookie in SimpleCookie(value).items():
                    if cookie.value:
                        self.jar[key] = cookie.value
                    else:
                        self.jar.pop(key, None)

    def send_response(self, code, message=None):
        self.status = code

    def send_header(self, *a):
        pass

    def end_headers(self):
        pass


class Lines:
    """What the app writes while it works goes out at once."""
    def __init__(self, tell):
        self.tell = tell

    def write(self, data):
        self.tell(data)

    def flush(self):
        pass


def too_many(address):
    """A simple limit, so one person cannot use up the free AI for everybody."""
    with _seen_lock:
        now = time.time()
        for old in [k for k, v in _seen.items() if v[-1] < now - WINDOW]:
            del _seen[old]
        times = [t for t in _seen.get(address, []) if t > now - WINDOW]
        if len(times) >= MESSAGES:
            return True
        _seen[address] = [*times, now]
        return False


def work(ask, address, tell):
    """Do one request. Returns the last line: the answer, and the new copy if it changed."""
    path, method, body = ask.get("path"), ask.get("method"), ask.get("body") or {}
    plain = urlsplit(path).path if isinstance(path, str) else ""
    if (method, plain) not in {*(("GET", p) for p in GET), *(("POST", p) for p in POST)} or not isinstance(body, dict):
        return {"status": 404, "body": json.dumps({"error": "Not found"})}
    if plain == "/chat-message" and "text" in body and too_many(address):
        return {"status": 429, "body": json.dumps({"error": "That was a lot of messages. Please wait 10 minutes, then go on."})}
    if plain == "/login" and str(body.get("name") or "").strip().lower() == STAFF["email"]:
        body = {**body, "name": STAFF["name"]}
    old = unpack(ask["state"]) if ask.get("state") else None
    db, jar = old or (fresh(), {})
    with tempfile.TemporaryDirectory() as folder:
        file = pathlib.Path(folder) / "copy.db"
        file.write_bytes(db)
        place = claims.PLACE.set(file)
        try:
            visit = Visit(method, path, body, jar, tell)
            (visit.do_POST if method == "POST" else visit.do_GET)()
        finally:
            claims.PLACE.reset(place)
        answer = {"status": visit.status, "body": visit.answer_text}
        if method == "POST" or not old:
            answer["state"] = pack(file.read_bytes(), jar)
            if len(answer["state"]) > BIGGEST - 100_000:
                raise TooBig
    return answer


def app(environ, start_response):
    """The only address online: POST /api. Every line of the answer is JSON, and the last one has the end."""
    def refuse(code, words):
        start_response(code, [("Content-Type", "application/json"), ("Cache-Control", "no-store")])
        return [json.dumps({"error": words}).encode()]

    origin, host = environ.get("HTTP_ORIGIN"), environ.get("HTTP_X_FORWARDED_HOST") or environ.get("HTTP_HOST")
    if environ["REQUEST_METHOD"] != "POST" or not environ.get("CONTENT_TYPE", "").startswith("application/json") or (origin and urlsplit(origin).netloc != host):
        return refuse("400 Bad Request", "Bad request")
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= BIGGEST:
            return refuse("413 Content Too Large", "This copy is full. Press Start over.")
        ask = json.loads(environ["wsgi.input"].read(size))
        if not isinstance(ask, dict):
            raise ValueError
    except ValueError:
        return refuse("400 Bad Request", "Bad request")
    address = (environ.get("HTTP_X_REAL_IP") or environ.get("REMOTE_ADDR") or "").strip()
    out = queue.Queue()

    def run():
        try:
            end = work(ask, address, out.put)
        except TooBig:
            end = {"status": 413, "body": json.dumps({"error": "This copy is full. Press Start over."})}
        except Exception as error:  # never print what people wrote
            print(f"A request failed: {type(error).__name__}", flush=True)
            end = {"status": 500, "body": json.dumps({"error": "Something went wrong. Please try again."})}
        out.put(json.dumps({"end": end}).encode() + b"\n")
        out.put(None)
    threading.Thread(target=run, daemon=True).start()
    start_response("200 OK", [("Content-Type", "application/x-ndjson"), ("Cache-Control", "no-store"), ("X-Accel-Buffering", "no")])
    return iter(out.get, None)


def try_here(environ, start_response):
    """Only for this computer: shows the built pages too, the way Vercel does."""
    path = environ["PATH_INFO"]
    if path == "/api":
        return app(environ, start_response)
    root = (HERE / "dist").resolve()
    found = next((f for f in (root / path.lstrip("/"), root / (path.lstrip("/") + ".html"), root / path.lstrip("/") / "index.html") if f.is_file() and f.resolve().is_relative_to(root)), None)
    start_response("200 OK" if found else "404 Not Found", [("Content-Type", mimetypes.guess_type(found)[0] or "text/plain" if found else "text/plain"), ("Cache-Control", "no-store")])
    return [found.read_bytes() if found else b"Not found"]


if __name__ == "__main__":
    from socketserver import ThreadingMixIn
    from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

    class Server(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    class Quiet(WSGIRequestHandler):
        def log_message(self, *a):
            pass
    port = int(os.environ.get("PORT") or 8780)
    print(f"Ready. Open http://localhost:{port}", flush=True)
    make_server("127.0.0.1", port, try_here, Server, Quiet).serve_forever()
