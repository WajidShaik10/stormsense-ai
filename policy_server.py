"""An MCP server with one tool: find_policy.

MCP is a standard way for AI apps to use tools. Any MCP app can start this file and use the tool.
It speaks JSON, one message on each line: questions come in on stdin, answers go out on stdout.
Rules: https://modelcontextprotocol.io/specification/2026-07-28
"""
import json
import re
import sys

from policy_tool import find_policy

NEW, OLD = "2026-07-28", ("2025-11-25", "2025-06-18")  # older apps start with "initialize"
META = "io.modelcontextprotocol/"
SERVER = {"name": "stormdesk-policies", "version": "1.0.0"}
POLICY = {
    "type": "object", "required": ["number", "zip", "name", "active", "wind", "flood", "deductible", "hotel_limit"],
    "properties": {"number": {"type": "string"}, "zip": {"type": "string"}, "name": {"type": "string"}, "active": {"type": "boolean"},
                   "wind": {"type": "boolean"}, "flood": {"type": "boolean"}, "deductible": {"type": "integer"}, "hotel_limit": {"type": "integer"}},
}
TOOL = {
    "name": "find_policy", "title": "Find a policy",
    "description": "Find one home insurance policy. The policy number and the ZIP code must both match. It only reads, and never changes anything.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["policy_number", "zip_code"], "properties": {
        "policy_number": {"type": "string", "description": "Like SD-1001"},
        "zip_code": {"type": "string", "description": "5 digits"}}},
    "outputSchema": {"type": "object", "required": ["found"], "properties": {"found": {"type": "boolean"}, "policy": POLICY}},
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


class Problem(Exception):
    def __init__(self, code, text, data=None):
        super().__init__(text)
        self.error = {"code": code, "message": text, **({"data": data} if data else {})}


def use_tool(params):
    if params.get("name") != TOOL["name"]:
        raise Problem(-32602, "Unknown tool")
    given = params.get("arguments")
    number, zip_code = (given.get("policy_number"), given.get("zip_code")) if isinstance(given, dict) else (None, None)
    if not (isinstance(number, str) and re.fullmatch(r"SD-[0-9]{4}", number) and isinstance(zip_code, str) and re.fullmatch(r"[0-9]{5}", zip_code)):
        return {"content": [{"type": "text", "text": "Send policy_number like SD-1001 and zip_code with 5 digits."}], "isError": True}
    try:
        policy = find_policy(number, zip_code)
    except (OSError, ValueError, KeyError):
        return {"content": [{"type": "text", "text": "The policy list cannot be read now."}], "isError": True}
    answer = {"found": bool(policy), **({"policy": policy} if policy else {})}
    return {"content": [{"type": "text", "text": json.dumps(answer)}], "structuredContent": answer, "isError": False}


class Server:
    old_app = False

    def work(self, method, params):
        if method == "initialize":
            self.old_app = True
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in OLD else OLD[0], "capabilities": {"tools": {}}, "serverInfo": SERVER}
        if not self.old_app:
            meta = params.get("_meta")
            if not isinstance(meta, dict) or META + "protocolVersion" not in meta or not isinstance(meta.get(META + "clientCapabilities"), dict):
                raise Problem(-32602, "Send the protocol version and client capabilities in _meta")
            if meta[META + "protocolVersion"] != NEW:
                raise Problem(-32022, "Unsupported protocol version", {"supported": [NEW, *OLD], "requested": meta[META + "protocolVersion"]})
        if method == "server/discover" and not self.old_app:
            return {"supportedVersions": [NEW, *OLD], "capabilities": {"tools": {}}, "ttlMs": 3600000, "cacheScope": "public", "_meta": {META + "serverInfo": SERVER}}
        if method == "ping" and self.old_app:
            return {}
        if method == "tools/list":
            return {"tools": [TOOL], **({} if self.old_app else {"ttlMs": 3600000, "cacheScope": "public"})}
        if method == "tools/call":
            return use_tool(params)
        raise Problem(-32601, "Unknown method")

    def answer(self, line):
        """One line in, one answer out. A message without an id gets no answer."""
        try:
            message = json.loads(line)
        except ValueError:
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "This is not JSON"}}
        if not isinstance(message, dict) or not isinstance(message.get("method"), str) or not isinstance(message.get("params", {}), dict):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "This is not a request"}}
        if "id" not in message:
            return None
        head = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            result = self.work(message["method"], message.get("params", {}))
            return {**head, "result": result if self.old_app else {"resultType": "complete", **result}}
        except Problem as problem:
            return {**head, "error": problem.error}


if __name__ == "__main__":
    server = Server()
    for line in sys.stdin:
        if line.strip() and (reply := server.answer(line)):
            print(json.dumps(reply), flush=True)
