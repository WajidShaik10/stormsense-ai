"""Tests the online AI and the backup with a pretend server. Nothing is sent to the internet. Run: .venv/bin/python test_model.py"""
import json, os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
os.environ["STORM_AI"] = "local"
import model
from agent import INSTRUCTIONS, no_list, shape
from model import OnlineFirst, ask, make_chain, strict
from talk import make_writer, react

GOOD = {"facts": [{"words": "a tree fell", "fact": "tree_on_house", "answer": "yes"}], "question": "none"}

class Fake(BaseHTTPRequestHandler):
    code, seen = 200, []
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); online = self.path.startswith("/online")
        Fake.seen.append(("online" if online else "local", body, self.headers["Authorization"]))
        code = Fake.code if online else 200
        words = json.dumps(Fake.answer) if "response_format" in body else "I'm so sorry. That's a lot to take in."
        if code != 200: out, kind = b'{"error":{"message":"no"}}', "application/json"
        elif body.get("stream"): out, kind = f"data: {json.dumps({'id': 'x', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'm', 'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': words}, 'finish_reason': None}]})}\n\ndata: [DONE]\n\n".encode(), "text/event-stream"
        else: out, kind = json.dumps({"id": "x", "object": "chat.completion", "created": 1, "model": "m", "choices": [{"index": 0, "message": {"role": "assistant", "content": words}, "finish_reason": "stop"}]}).encode(), "application/json"
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(out)))
        if code == 429: self.send_header("retry-after", "50")
        self.end_headers(); self.wfile.write(out)
    def log_message(self, *a): pass
Fake.answer = GOOD
web = HTTPServer(("127.0.0.1", 0), Fake); threading.Thread(target=web.serve_forever, daemon=True).start()
HERE = f"http://127.0.0.1:{web.server_port}"
chain = make_chain(shape(), HERE + "/v1", key="test-key", online_address=HERE + "/online")
who = lambda: [w for w, _, _ in Fake.seen]
def run(text="a tree fell, SD-1001 11111, a@b.com"):
    Fake.seen.clear(); return ask(chain, INSTRUCTIONS, text)

# The online AI answers. It gets the strict shape, and no policy number, ZIP code or email.
assert run() == GOOD and who() == ["online"]
_, body, key = Fake.seen[0]; sent = json.dumps(body)
assert key == "Bearer test-key" and body["model"] == model.ONLINE_MODEL and "keep_alive" not in body and body["reasoning_effort"] == "none" and not body.get("stream")
assert "SD-1001" not in body["messages"][1]["content"] and "11111" not in body["messages"][1]["content"] and "a@b.com" not in sent
form = body["response_format"]["json_schema"]; assert form["strict"] is True and form["schema"]["additionalProperties"] is False and form["schema"]["properties"]["facts"]["items"]["additionalProperties"] is False and "maxItems" not in sent
# The backup: limit used up, wrong key, server broken. The local AI answers, and the online one is not asked again at once.
for Fake.code in (429, 401, 500):
    OnlineFirst.rests = {}
    assert run() == GOOD and who() == ["online"] * (1 if Fake.code == 401 else 3) + ["local"], (Fake.code, who())
    assert run() == GOOD and who() == ["local"], who()
Fake.code, OnlineFirst.rests = 200, {}; run(); assert who() == ["online"]
# One AI is resting: the next online one answers, in the same strict shape.
import time
OnlineFirst.rests = {model.ONLINE_MODEL: time.time() + 60}; assert run() == GOOD and who() == ["online"] and Fake.seen[0][1]["model"] == model.SPARE_MODELS[0] and Fake.seen[0][1]["response_format"]["json_schema"]["strict"] is True
OnlineFirst.rests = {}
# The kind words use the same backup.
writer = make_writer(HERE + "/v1", "test-key", HERE + "/online")
Fake.seen.clear(); assert react("a tree fell on my roof", [], writer=writer).startswith("I'm so sorry.") and who() == ["online"]
Fake.code = 429; Fake.seen.clear(); assert react("a tree fell on my roof", [], writer=writer).startswith("I'm so sorry.") and who() == ["online"] * 3 + ["local"]
# A finished list of empty answers is cleaned, but not read a second time.
Fake.code, OnlineFirst.rests = 200, {}
Fake.answer = {"facts": [{"words": "hello", "fact": f, "answer": "no"} for f in ("destroyed", "power_out", "fire_or_gas")], "question": "time"}
Fake.seen.clear(); assert ask(chain, INSTRUCTIONS, "hello", no_list) == {"facts": [], "question": "time"} and len(who()) == 1
# Parts in another order are put right, so the page can show the facts.
Fake.answer = {"question": "none", "facts": [{"answer": "yes", "fact": "tree_on_house", "words": "a tree fell"}]}
texts = []; ask(chain, INSTRUCTIONS, "a tree fell", lambda x: texts.append(x)); assert '{"words": "a tree fell", "fact": "tree_on_house", "answer": "yes"}' in texts[0]
# No key: only the AI on this computer.
assert model.KEY == "" and model.about() == {"online": False, "name": ""} and not isinstance(make_chain(shape()), OnlineFirst)
print("All online AI tests pass")
