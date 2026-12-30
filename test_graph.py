"""Tests saving chats, on a database that is thrown away. Run: python3 test_graph.py"""
import json, os, pathlib, sqlite3, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).parent
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"] = str(pathlib.Path(FOLDER.name) / "test.db")
os.environ["LANGSMITH_TRACING"] = "true"  # graph.py must switch this off
import claims
from agent import ASK, ASK_POLICY, BOTH_SAFETY
from graph import build, load, send
from talk import natural
from langsmith.utils import tracing_is_enabled
assert not tracing_is_enabled()

TREE = {"question": "none", "kind_words": "That sounds hard for you", "facts": [{"words": "tree hit the roof", "fact": "tree_on_house", "answer": "yes"}]}
def ai(message, question=None): return TREE if "tree" in message else {"question": "none", "kind_words": "", "facts": []}

# Every message is sent by a new program, so nothing can be left in memory.
CODE = """import sys,json
sys.path.insert(0, %r)
from test_graph_ai import ai
from graph import build, send
print(json.dumps(send(build(ai), "chat-1", sys.argv[1])["answer"]))""" % str(HERE)
helper = pathlib.Path(FOLDER.name) / "test_graph_ai.py"
helper.write_text(f"TREE = {TREE!r}\ndef ai(message, question=None): return TREE if 'tree' in message else {{'question': 'none', 'kind_words': '', 'facts': []}}\n")
def fresh(text):
    p = subprocess.run([sys.executable, "-B", "-c", CODE, text], capture_output=True, text=True, timeout=30, env={**os.environ, "PYTHONPATH": FOLDER.name})
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)
hello = fresh("")["say"]; assert "tell me what happened" in hello and "policy number" in hello
assert fresh("a tree hit the roof")["say"].endswith(ASK[BOTH_SAFETY])
fresh("not sure"); r = fresh("no"); assert r["say"].endswith(ASK["water_near_electrics"])
fresh("no"); fresh("no"); assert natural(ASK_POLICY) in fresh("yes")["say"]; assert "ZIP" in fresh("SD - 1001")["say"]
r = fresh("11111"); assert r["done"] and r["policy"]["name"] == "Ana Rivera" and r["claim"] == 1 and r["say"].endswith("Your claim number is 1.")

# The chat, the claim and the staff screen agree. Another chat knows nothing about it.
g = build(ai); saved = load(g, "chat-1"); claim = claims.all_claims()[0]
assert saved["messages"][-1]["text"] == r["say"] and [m["text"] for m in claim["messages"] if m["who"] == "customer"] == ["a tree hit the roof", "not sure", "no", "no", "no", "yes", "SD - 1001", "11111"]
assert load(g, "chat-2") is None; send(g, "chat-2", ""); assert load(g, "chat-2")["chat"]["facts"] == {} and load(g, "chat-1")["claim"] == 1
send(g, "chat-1", "thank you"); assert len(claims.all_claims()) == 1 and claims.all_claims()[0]["version"] == 1
assert sqlite3.connect(claims.FILE).execute("SELECT count(*) FROM chats").fetchone()[0] == 2
r = send(g, "chat-1", "   ")["answer"]; assert "few words" in r["say"]

# If the claim cannot be saved, the agent says so, and the next message saves it.
def broken(*a): raise sqlite3.OperationalError("disk full")
bad = build(ai, save=broken); send(bad, "chat-3", "")
for t in ("a tree hit the roof", "no", "no", "no", "yes"): send(bad, "chat-3", t)
r = send(bad, "chat-3", "skip")["answer"]; assert "could not save your claim" in r["say"] and r["claim"] is None
r = send(g, "chat-3", "hello")["answer"]; assert r["claim"] == 2 and "claim number is 2" in r["say"]
# If a step breaks in the middle, the chat stays as it was, and the message can be sent again.
def crash(m, q=None): raise RuntimeError("stopped")
send(g, "chat-4", ""); before = load(g, "chat-4")["messages"]
try: send(build(crash), "chat-4", "a tree hit the roof")
except RuntimeError: pass
else: raise AssertionError
assert load(g, "chat-4")["messages"] == before
assert send(g, "chat-4", "a tree hit the roof")["answer"]["say"].endswith(ASK[BOTH_SAFETY]) and len(load(g, "chat-4")["messages"]) == 3
print("All graph and saving tests pass")

# The page hears every real step in order, and the answer is the same as without watching.
send(g, "chat-5", ""); steps = []; r = send(g, "chat-5", "a tree hit the roof", tell=steps.append)["answer"]
name = lambda: [(s["step"], bool(s.get("done"))) for s in steps]
assert name() == [("read", False), ("read", True), ("rules", False), ("rules", True)] and r["say"].endswith(ASK[BOTH_SAFETY]), steps
for t in ("no", "no", "no", "yes"): send(g, "chat-5", t)
steps.clear(); r = send(g, "chat-5", "SD-1001 11111", tell=steps.append)["answer"]
assert [s for s, done in name() if done] == ["policy", "rules", "claim"] and any(s["text"] == f"Claim {r['claim']} is saved" for s in steps), steps
print("Live steps pass")
