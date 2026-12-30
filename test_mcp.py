"""Tests the MCP server and the agent's side of it. Run: python3 test_mcp.py"""
import json, pathlib, subprocess, sys, threading, time
from mcp_client import Client, POLICIES, ToolDown, find_policy
from policy_server import META, NEW, POLICY, TOOL, Server

FILE = str(pathlib.Path(__file__).with_name("policy_server.py"))
def ask(method, params=None, server=None, version=NEW, **more):
    meta = {META + "protocolVersion": version, META + "clientCapabilities": {}}
    return (server or Server()).answer(json.dumps({"jsonrpc": "2.0", "id": 7, "method": method, "params": {**(params or {}), "_meta": meta}, **more}))
def call(arguments, name="find_policy"): return ask("tools/call", {"name": name, "arguments": arguments})
good = {"policy_number": "SD-1001", "zip_code": "11111"}

# The new way (2026-07-28): no handshake, and every message carries the version.
r = ask("server/discover")["result"]; assert r["resultType"] == "complete" and NEW in r["supportedVersions"] and "tools" in r["capabilities"]
assert ask("tools/list")["result"]["tools"] == [TOOL]
r = call(good); assert r["id"] == 7 and r["result"]["structuredContent"]["policy"]["name"] == "Ana Rivera" and json.loads(r["result"]["content"][0]["text"]) == r["result"]["structuredContent"]
assert set(r["result"]["structuredContent"]["policy"]) == set(POLICY["required"])
# A wrong number and a wrong ZIP code get exactly the same answer.
assert call({**good, "zip_code": "22222"}) == call({"policy_number": "SD-9999", "zip_code": "11111"}) and call({**good, "zip_code": "22222"})["result"]["structuredContent"] == {"found": False}
for bad in (None, [], {}, {"policy_number": "SD-1001"}, {**good, "zip_code": 11111}, {**good, "policy_number": "../x"}, {**good, "zip_code": "11111\n"}, {**good, "policy_number": ["SD-1001"]}):
    assert call(bad)["result"]["isError"] is True, bad
assert call(good, "delete_policy")["error"]["code"] == call(good, ["x"])["error"]["code"] == -32602
assert ask("nope")["error"]["code"] == -32601 and ask("tools/list", version="1900-01-01")["error"]["data"]["supported"][0] == NEW and ask("tools/list", version="1900-01-01")["error"]["code"] == -32022
s = Server(); assert s.answer('{"jsonrpc":"2.0","id":1,"method":"tools/list"}')["error"]["code"] == -32602
assert s.answer("not json")["error"]["code"] == -32700 and s.answer("[]")["error"]["code"] == s.answer('{"id":1,"method":5}')["error"]["code"] == -32600
assert s.answer('{"jsonrpc":"2.0","method":"notifications/cancelled"}') is None
# The old way: a real program, with a handshake first. Only answers may come out, one on each line.
lines = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "old", "version": "1"}}},
         {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"}, {"id": 3, "method": "tools/call", "params": {"name": "find_policy", "arguments": good}}, {"id": 4, "method": "ping"}]
p = subprocess.run([sys.executable, FILE], input="".join(json.dumps({"jsonrpc": "2.0", **l}) + "\n" for l in lines), capture_output=True, text=True, timeout=10)
out = [json.loads(l) for l in p.stdout.splitlines()]; assert p.returncode == 0 and not p.stderr and [o["id"] for o in out] == [1, 2, 3, 4]
assert out[0]["result"]["protocolVersion"] == "2025-06-18" and out[2]["result"]["structuredContent"]["found"] and out[3]["result"] == {}

# The agent's side, with the real server. If the server is stopped, it starts again by itself.
assert find_policy("SD-1002", "22222")["name"] == "Ben Carter" and find_policy("SD-1002", "11111") is None
first = POLICIES.program; first.kill(); first.wait(); assert find_policy("SD-1001", "11111")["name"] == "Ana Rivera" and POLICIES.program is not first
got = []; threads = [threading.Thread(target=lambda n=n: got.append((n, find_policy(f"SD-100{n}", str(n) * 5)["number"]))) for n in (1, 2, 3, 4) * 5]
[t.start() for t in threads]; [t.join() for t in threads]; assert len(got) == 20 and all(b == f"SD-100{a}" for a, b in got)
# Bad servers. Each one must give ToolDown, never a policy and never a long wait.
FAKE = """import json,sys
for l in sys.stdin:
    m=json.loads(l)
    r={"supportedVersions":["2026-07-28"]} if m["method"]=="server/discover" else %s
    print(json.dumps({"jsonrpc":"2.0","id":m["id"],"result":r}),flush=True)"""
P = {"number": "SD-1001", "zip": "11111", "name": "A", "active": True, "wind": True, "flood": True, "deductible": 1, "hotel_limit": 1}
def fake(policy, found=True): return [sys.executable, "-c", FAKE % repr({"structuredContent": {"found": found, "policy": policy}})]
assert find_policy("SD-1001", "11111", Client(fake({**P, "extra": "x"}))) == P
for command in (["/no/such/program"], [sys.executable, "-c", "pass"], [sys.executable, "-c", "print('hello');input()"], [sys.executable, "-c", "import time;time.sleep(9)"],
                fake({**P, "number": "SD-1002"}), fake({**P, "hotel_limit": "a lot"}), fake({**P, "deductible": -5}), fake({**P, "active": 1}), fake(None), fake(P, "yes"),
                [sys.executable, "-c", FAKE % repr({"isError": True, "content": []})], [sys.executable, "-c", FAKE % repr({"resultType": "input_required"})]):
    client, start = Client(command, wait=0.6), time.time()
    try: find_policy("SD-1001", "11111", client)
    except ToolDown: pass
    else: raise AssertionError(command)
    client.stop(); assert time.time() - start < 6, command
print("All MCP tests pass")
