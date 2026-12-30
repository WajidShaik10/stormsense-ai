"""Tests what leaves this computer, with a pretend Langfuse server and a pretend AI. Run: .venv/bin/python test_tracing.py"""
import contextlib, gzip, http.server, io, json, os, pathlib, tempfile, threading, time
FOLDER = pathlib.Path(tempfile.mkdtemp()); os.environ["STORMDESK_DB"] = str(FOLDER / "test.db")
from graph import build, load, send
import tracing
from agent import INSTRUCTIONS, shape
from model import ask, make_chain
from langfuse import get_client
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

SPANS, RAW, MODE = [], [], {"code": 200}
AI = {"question": "none", "kind_words": "That sounds hard", "facts": [{"words": "tree hit the roof", "fact": "tree_on_house", "answer": "yes"}]}


class Web(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body, out, code = self.rfile.read(int(self.headers.get("Content-Length") or 0)), b"", 200
        if "chat/completions" in self.path:
            assert json.loads(body)["stream"]
            half = len(json.dumps(AI)) // 2; pieces = [json.dumps(AI)[:half], json.dumps(AI)[half:]]
            chunk = lambda text, end=None: b"data: " + json.dumps({"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "qwen3:8b", "choices": [{"index": 0, "finish_reason": end, "delta": {"role": "assistant", "content": text}}]}).encode() + b"\n\n"
            out = b"".join(map(chunk, pieces)) + chunk("", "stop") + b"data: [DONE]\n\n"
        else:
            code = MODE["code"]
            body = gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body
            RAW.append(body)
            if "traces" in self.path:
                request = ExportTraceServiceRequest(); request.ParseFromString(body)
                SPANS.extend(s for x in request.resource_spans for y in x.scope_spans for s in y.spans)
        self.send_response(code); self.send_header("Content-Type", "text/event-stream" if out else "application/x-protobuf")
        self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)

    def log_message(self, *a): pass


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web); threading.Thread(target=web.serve_forever, daemon=True).start()
here = f"http://127.0.0.1:{web.server_port}"


# No file, empty keys or an unsafe address: it stays off. The secret key is never printed.
def start(text):
    file = FOLDER / "k.env"; file.write_text(text); said = io.StringIO()
    with contextlib.redirect_stdout(said): watch = tracing.start(file)
    assert "sk-secret" not in said.getvalue()
    return watch, said.getvalue()
assert tracing.start(FOLDER / "none.env") == [] and start("LANGFUSE_PUBLIC_KEY=\nLANGFUSE_SECRET_KEY=\n")[0] == []
watch, said = start("LANGFUSE_PUBLIC_KEY=pk-1\nLANGFUSE_SECRET_KEY=sk-secret\nLANGFUSE_BASE_URL=http://example.com")
assert watch == [] and "did not start" in said
for a, b in {"SD - 1001, 11111": "[policy], [zip]", "a@b.com": "[email]", "call (201) 555-0123": "call [phone]", "3 feet, 2 rooms": "3 feet, 2 rooms", "sd1001 11111-2222": "[policy] [zip]"}.items():
    assert tracing.hide(a) == b, (a, tracing.hide(a))

# A full chat with Langfuse on.
watch, said = start(f"# mine\nLANGFUSE_PUBLIC_KEY=pk-1\nLANGFUSE_SECRET_KEY='sk-secret'\nLANGFUSE_BASE_URL={here}\n"); assert len(watch) == 1, said
chain = make_chain(shape(), here + "/v1")
graph = build(lambda message, *_: ask(chain, INSTRUCTIONS, message))
answer = send(graph, "chat-1", "", watch)["answer"]
answer = send(graph, "chat-1", "a tree hit the roof, call 201-555-0123 or me@home.com, policy SD-1001 zip 11111", watch)["answer"]
for _ in range(15):
    if answer["done"]: break
    answer = send(graph, "chat-1", "yes" if "safe" in answer["say"].lower() else "no", watch)["answer"]
assert answer["done"] and answer["policy"]["name"] == "Ana Rivera", answer
get_client().flush(); sent = b"".join(RAW).decode("utf-8", "replace")
names = {s.name for s in SPANS}; print("Langfuse sees these steps:", ", ".join(sorted(names)))
assert {"StormSense AI message", "notice", "policy_tool", "read_message", "decide", "save_claim"} <= names
ai = [str(s.attributes) for s in SPANS if any(a.key == "langfuse.observation.type" and a.value.string_value == "generation" for a in s.attributes)]
assert ai and "tree hit the roof" in ai[0] and "[policy]" in ai[0] and "kind_words" in ai[0], ai
for secret in ("SD-1001", "11111", "555-0123", "me@home.com", "Ana", "Rivera", "hotel_limit", "sk-secret", "claim number"):
    assert secret not in sent, f"this was sent: {secret}"
assert "chat-1" in sent  # so Langfuse can show one chat together
assert load(graph, "chat-1")["claim"] == 1

# Langfuse says no, or is broken. The customer notices nothing.
for code in (401, 500):
    MODE["code"] = code; began = time.time(); send(graph, f"c{code}", "", watch)
    assert send(graph, f"c{code}", "a tree hit the roof", watch)["answer"]["say"] and time.time() - began < 3

# If hiding breaks, nothing is sent.
MODE["code"] = 200; get_client().flush(); time.sleep(.3); count, keep = len(SPANS), tracing.HIDE; tracing.HIDE = None
send(graph, "c9", "", watch); send(graph, "c9", "a tree hit the roof", watch); get_client().flush(); assert len(SPANS) == count, "sent without hiding"
tracing.HIDE = keep

# Langfuse is gone completely.
web.shutdown(); web.server_close(); began = time.time()
graph = build(lambda message, *_: AI); send(graph, "c10", "", watch)
assert send(graph, "c10", "a tree hit the roof", watch)["answer"]["say"] and time.time() - began < 3
print("All Langfuse tests pass", flush=True)
os._exit(0)  # do not wait for the server we closed
