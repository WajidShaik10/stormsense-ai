"""The agent's side of MCP: start the policy server, ask it, and check what comes back."""
import atexit
import json
import pathlib
import queue
import subprocess
import sys
import threading

VERSION, META = "2026-07-28", "io.modelcontextprotocol/"
SHAPE = {"number": str, "zip": str, "name": str, "active": bool, "wind": bool, "flood": bool, "deductible": int, "hotel_limit": int}


class ToolDown(Exception):
    """The tool did not work. This is not the same as 'no such policy'."""


class Client:
    def __init__(self, command, wait=5):
        self.command, self.wait, self.lock = command, wait, threading.Lock()
        self.program, self.lines, self.last_id = None, None, 0

    def start(self):
        self.stop()
        try:
            self.program = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        except OSError as error:
            raise ToolDown("The tool server did not start") from error
        self.lines = queue.Queue()

        def listen(program=self.program, lines=self.lines):
            for line in program.stdout:
                lines.put(line)
            lines.put(None)  # the server stopped
        threading.Thread(target=listen, daemon=True).start()
        if VERSION not in self.ask("server/discover", {}).get("supportedVersions", []):
            raise ToolDown("The tool server speaks another version")

    def stop(self):
        if self.program:
            try:
                self.program.stdin.close()
                self.program.wait(1)
            except (OSError, subprocess.TimeoutExpired):
                self.program.kill()
                self.program.wait()
            self.program = None

    def ask(self, method, params):
        self.last_id += 1
        meta = {META + "protocolVersion": VERSION, META + "clientCapabilities": {}, META + "clientInfo": {"name": "stormdesk-agent", "version": "1.0.0"}}
        try:
            self.program.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.last_id, "method": method, "params": {**params, "_meta": meta}}) + "\n")
            self.program.stdin.flush()
            line = self.lines.get(timeout=self.wait)
            reply = json.loads(line) if line else None
        except (OSError, ValueError, queue.Empty) as error:
            raise ToolDown("The tool server did not answer") from error
        if not isinstance(reply, dict) or reply.get("id") != self.last_id or not isinstance(reply.get("result"), dict):
            raise ToolDown("The tool server sent a bad answer")
        if reply["result"].get("resultType", "complete") != "complete":
            raise ToolDown("The tool server wants something that we cannot give")
        return reply["result"]

    def use(self, tool, arguments):
        """Use a tool. If the server has stopped, start it again and try once more. Safe, because the tool only reads."""
        with self.lock:
            for last_try in (False, True):
                try:
                    if not self.program or self.program.poll() is not None:
                        self.start()
                    result = self.ask("tools/call", {"name": tool, "arguments": arguments})
                    break
                except ToolDown:
                    self.stop()
                    if last_try:
                        raise
        if result.get("isError") or not isinstance(result.get("structuredContent"), dict):
            raise ToolDown("The tool could not do this")
        return result["structuredContent"]


POLICIES = Client([sys.executable, str(pathlib.Path(__file__).with_name("policy_server.py"))])
atexit.register(POLICIES.stop)


def find_policy(number, zip_code, client=POLICIES):
    """Returns the policy, or None if nothing matches. We never trust the answer without a check."""
    answer = client.use("find_policy", {"policy_number": number, "zip_code": zip_code})
    if answer.get("found") is False:
        return None
    policy = answer.get("policy")
    if answer.get("found") is not True or not isinstance(policy, dict) or any(type(policy.get(k)) is not kind for k, kind in SHAPE.items()):
        raise ToolDown("The tool sent a policy that we cannot read")
    if (policy["number"], policy["zip"]) != (number, zip_code) or policy["deductible"] < 0 or policy["hotel_limit"] < 0:
        raise ToolDown("The tool sent the wrong policy")
    return {k: policy[k] for k in SHAPE}
