"""The agent as a LangGraph graph. Each box is one step. Run this file to see the picture as text.

LangGraph does two things here: it runs the steps in the right order, and it saves the chat after every message.
The AI only works in the read_message box. It never chooses where to go next: plain code does.
"""
import sqlite3
from typing import TypedDict

import model  # first, because it switches the online log off
from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

import claims
from agent import HELP, TELL, Chat, ask_ai, topic_of
from decision_tree import SAFETY
from mcp_client import find_policy
from talk import join, natural


class State(TypedDict, total=False):
    text: str           # the new message
    chat: dict          # what the agent remembers: facts, proof, policy, stage
    can_look_up: bool   # we have a policy number and a ZIP code
    seen: dict | None   # what the AI read in this message
    answer: dict        # what the page shows
    messages: list      # the whole conversation
    claim: int | None   # the claim number, once it is saved


class SqliteSaver(BaseCheckpointSaver):
    """Keeps the newest state of every chat in stormdesk.db.

    We save once, at the end of each message. If the app stops in the middle, the customer sends that message again.
    """

    def get_tuple(self, config):
        key = config["configurable"]["thread_id"]
        row = claims.run(lambda db: db.execute("SELECT * FROM chats WHERE id = ?", (key,)).fetchone())
        if not row:
            return None
        return CheckpointTuple({"configurable": {"thread_id": key, "checkpoint_ns": "", "checkpoint_id": row["step"]}},
                               self.serde.loads_typed((row["state_kind"], row["state"])), self.serde.loads_typed((row["about_kind"], row["about"])), None, [])

    def put(self, config, checkpoint, metadata, new_versions):
        key = config["configurable"]["thread_id"]
        state, about = self.serde.dumps_typed(checkpoint), self.serde.dumps_typed(metadata)
        claims.run(lambda db: db.execute("INSERT OR REPLACE INTO chats VALUES (?,?,?,?,?,?,?)", (key, checkpoint["id"], claims.now(), *state, *about)))
        return {"configurable": {"thread_id": key, "checkpoint_ns": "", "checkpoint_id": checkpoint["id"]}}

    def put_writes(self, config, writes, task_id, task_path=""):
        pass  # half-finished steps are not kept. They run again


def build(ai=ask_ai, find=find_policy, save=claims.save, quote=claims.quote_now, saver=None, warm=None):
    """warm: writes the friendly reaction (talk.react). Without it, the agent uses its own simple words."""
    def chat_of(state):
        return Chat.unpack(state["chat"], ai, find)

    def greet(state):
        chat = Chat(ai, find)
        hello = natural(chat.greet(state["text"]))
        return {"chat": chat.pack(), "answer": {**chat.say(hello), "warm": None}, "messages": [{"who": "agent", "text": hello}], "claim": None}

    def notice(state):
        chat = chat_of(state)
        ready = chat.notice(state["text"])
        return {"chat": chat.pack(), "can_look_up": ready, "seen": None}

    def policy_tool(state):
        chat, tell = chat_of(state), get_stream_writer()
        tell({"step": "policy", "text": f"Looking up policy {chat.number}"})
        chat.look_up()
        tell({"step": "policy", "done": True, "text": "Found your policy" if chat.policy else "The policy system does not answer" if chat.tool_down else "No policy matches"})
        return {"chat": chat.pack()}

    def read_message(state):
        chat, tell = chat_of(state), get_stream_writer()
        words = None
        if warm and topic_of(state["text"]) not in HELP:  # first a human word, then the careful reading
            words = warm(state["text"], state["messages"], lambda text: tell({"warm": text}))
            if words:
                tell({"warm": words, "done": True})
        tell({"step": "read", "text": "Reading your message"})
        before, watching = len(chat.log), TELL.set(tell)
        try:
            seen = chat.understand(state["text"])
        finally:
            TELL.reset(watching)
        said = next((x["text"] for x in chat.log[before:] if x["text"].startswith(("Read ", "Wrote ", "Could "))), "Read your answer")
        tell({"step": "read", "done": True, "text": said})
        return {"chat": chat.pack(), "seen": {**seen, "warm": words}}

    def decide(state, config):
        chat, tell = chat_of(state), get_stream_writer()
        tell({"step": "rules", "text": "Choosing the next step"})
        chat.quote = quote(config["configurable"]["thread_id"]) if chat.stage == "done" else None
        answer, words = chat.decide(state["text"], state["can_look_up"], state["seen"]), (state["seen"] or {}).get("warm")
        say = natural(join(words, answer["say"]))
        answer = {**answer, "say": say, "warm": words if words and say.startswith(words) else None, "claim": state["claim"]}
        tell({"step": "rules", "done": True, "text": {"asking": "Picked the next question", "confirm": "Put your story together", "policy": "Ready to check your policy",
                                                      "done": "Checked the rules"}.get(chat.stage, "Listening")})
        new = [{"who": "customer", "text": state["text"]}] if state["text"] else []
        return {"chat": chat.pack(), "answer": answer, "messages": state["messages"] + new + [{"who": "agent", "text": answer["say"]}]}

    def save_claim(state, config):
        answer, number = state["answer"], state["claim"]
        story = {name: answer[name] for name in ("result", "form", "also")}
        extra, tell = "", get_stream_writer()
        tell({"step": "claim", "text": "Updating your claim" if state["claim"] else "Saving your claim"})
        try:
            number = save(config["configurable"]["thread_id"], chat_of(state).all_facts(), answer["policy"], {**story, "messages": state["messages"]})
            if number and not state["claim"] and answer["result"]["result"] != SAFETY:
                extra = f"\n\nYour claim number is {number}."
        except sqlite3.Error:
            extra = "\n\nI could not save your claim. Please send one more message, so I can try again."
        tell({"step": "claim", "done": True, "text": "Could not save it" if "could not save" in extra else f"Claim {number} is saved" if number else "Checked your claim"})
        say = answer["say"] + extra
        return {"answer": {**answer, "say": say, "claim": number}, "claim": number, "messages": state["messages"][:-1] + [{"who": "agent", "text": say}]}

    def read_or_decide(state):
        return "read_message" if chat_of(state).must_read(state["text"]) else "decide"

    g = StateGraph(State)
    for step in (greet, notice, policy_tool, read_message, decide, save_claim):
        g.add_node(step.__name__, step)
    g.add_conditional_edges(START, lambda s: "notice" if s.get("chat") else "greet", ["greet", "notice"])
    g.add_edge("greet", END)
    g.add_conditional_edges("notice", lambda s: "policy_tool" if s["can_look_up"] else read_or_decide(s), ["policy_tool", "read_message", "decide"])
    g.add_conditional_edges("policy_tool", read_or_decide, ["read_message", "decide"])
    g.add_edge("read_message", "decide")
    g.add_conditional_edges("decide", lambda s: "save_claim" if s["answer"]["done"] else END, ["save_claim", END])
    g.add_edge("save_claim", END)
    return g.compile(checkpointer=saver or SqliteSaver())


def where(key):
    return {"configurable": {"thread_id": key}}


def send(graph, key, text, callbacks=(), tell=None):
    """Send one message through the graph. The first call of a new chat only greets.
    For a signed in customer, that first text is the policy number and the ZIP code.

    callbacks: who watches the steps. That is Langfuse, or nobody.
    tell: gets every step when it really starts and ends, so the page can show it live.
    """
    about = {"run_name": "StormSense AI message", "metadata": {"langfuse_session_id": key}, "callbacks": list(callbacks)}
    result = None
    for kind, data in graph.stream({"text": text.strip()[:2000]}, {**where(key), **about}, durability="exit", stream_mode=["custom", "values"]):
        if kind == "values":
            result = data
        elif tell:
            tell(data)
    return result


def load(graph, key):
    """The saved chat, or None if there is no such chat."""
    return graph.get_state(where(key)).values or None


if __name__ == "__main__":
    print(build().get_graph().draw_mermaid())
