"""The AI call, made with LangChain. To try another AI, change only this file.

There are two AIs:
- the one on this computer (Ollama). Customer messages never leave the computer.
- an online one (Groq). It is used only if ai.env has a key. Then the message text goes to Groq, so use made-up stories only.
  Policy numbers, ZIP codes, emails and phone numbers are hidden first.
If the online AI does not answer or the free limit is used up, the AI on this computer takes over.
"""
import json
import os
import pathlib
import time
import warnings
from types import SimpleNamespace

os.environ["LANGSMITH_TRACING"] = os.environ["LANGCHAIN_TRACING_V2"] = "false"  # never send chats to an online log
warnings.filterwarnings("ignore", message="Core Pydantic V1 functionality")
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from openai import APIStatusError, OpenAIError, RateLimitError

from tracing import hide

LOCAL_MODEL, ADDRESS = os.environ.get("STORM_MODEL") or "qwen3:8b", "http://127.0.0.1:11434/v1"  # Ollama speaks the same language as OpenAI, but locally
ONLINE_MODEL, ONLINE_ADDRESS = "qwen/qwen3.8-27b", "https://api.groq.com/openai/v1"
SPARE_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")  # each has an own free limit, so together they last three times as long
KEY_FILE = pathlib.Path(__file__).with_name("ai.env")


def read_key():
    """The online key, or "" if there is none. STORM_AI=local switches the online AI off."""
    if os.environ.get("STORM_AI") == "local":
        return ""
    if os.environ.get("GROQ_API_KEY"):  # on the public website
        return os.environ["GROQ_API_KEY"].strip()
    lines = KEY_FILE.read_text().splitlines() if KEY_FILE.exists() else []
    return next((x.split("=", 1)[1].strip().strip("\"'") for x in lines if x.strip().startswith("GROQ_API_KEY=")), "")


KEY = read_key()
MODEL = ONLINE_MODEL if KEY else LOCAL_MODEL


def strict(shape):
    """The online AI wants every object closed, and does not know maxItems."""
    if isinstance(shape, list):
        return [strict(x) for x in shape]
    if not isinstance(shape, dict):
        return shape
    out = {k: strict(v) for k, v in shape.items() if k != "maxItems"}
    return {**out, "additionalProperties": False} if out.get("type") == "object" else out


def in_order(text):
    """The online AI writes the parts of a fact in its own order. The agent expects words, fact, answer."""
    try:
        form = json.loads(text)
        form["facts"] = [{k: f[k] for k in ("words", "fact", "answer")} for f in form["facts"]]
        return json.dumps(form)
    except (ValueError, KeyError, TypeError):
        return text


class OnlineFirst:
    """Asks the online AIs, one after the other. If all fail, the AI on this computer answers. One that failed gets a rest."""
    rests = {}  # model: rest until this time. Shared: one limit for all calls

    def __init__(self, online, local, whole):
        self.online, self.local, self.whole = online, local, whole  # online: {model: chain}

    def stream(self, values):
        safe = {k: hide(v) if k in ("message", "chat") else v for k, v in values.items()}
        for name, chain in self.online.items():
            if time.time() < OnlineFirst.rests.get(name, 0):
                continue
            started = False
            try:
                if self.whole:  # answers in a fixed shape come in one piece
                    yield SimpleNamespace(content=in_order(chain.invoke(safe).content))
                    return
                for piece in chain.stream(safe):
                    started = started or bool(piece.content)
                    yield piece
                return
            except OpenAIError as error:
                self.rest(name, error)
                if started:
                    raise
        yield from self.local.stream(values)

    def rest(self, name, error):
        seconds, names = 20, [name]
        if isinstance(error, RateLimitError):
            try:
                seconds = float(error.response.headers.get("retry-after") or 60)
            except ValueError:
                seconds = 60
        elif isinstance(error, APIStatusError) and error.status_code in (401, 403):
            seconds, names = 600, [ONLINE_MODEL, *SPARE_MODELS]  # the same key for all
        for n in names:
            OnlineFirst.rests[n] = time.time() + min(max(seconds, 1), 3600)
        why = {401: "the key is wrong", 403: "the key is not allowed", 429: "the free limit is used up for now"}.get(getattr(error, "status_code", 0), type(error).__name__)
        print(f"{name} did not answer ({why}). The next AI takes over.", flush=True)  # never print the key


def with_backup(prompt, local, key, address, models=(ONLINE_MODEL, *SPARE_MODELS), whole=False, max_tokens=700, **settings):
    """The online AIs in front of the local one, if there is a key."""
    if not key:
        return prompt | local

    def online(name):
        thinks = name in SPARE_MODELS  # these always think a little first, and need room for it
        return prompt | ChatOpenAI(model=name, base_url=address, api_key=key, max_retries=0, timeout=12, max_tokens=max_tokens + 800 * thinks,
                                   extra_body={"reasoning_effort": "low", "include_reasoning": False} if thinks else {"reasoning_effort": "none"}, **settings)
    return OnlineFirst({name: online(name) for name in models}, prompt | local, whole)


def make_chain(shape, address=None, key=None, online_address=ONLINE_ADDRESS):
    """The prompt, then the model. The answer must have this shape. With an address, only that AI is used."""
    key = key if key is not None else "" if address else KEY
    prompt = ChatPromptTemplate([("system", "{instructions}"), ("user", "{message}")])
    form = lambda s, **more: {"response_format": {"type": "json_schema", "json_schema": {"name": "form", "schema": s, **more}}}
    local = ChatOpenAI(model=LOCAL_MODEL, base_url=address or ADDRESS, api_key="not-needed", temperature=0, max_tokens=700, timeout=90, max_retries=0,
                       model_kwargs=form(shape), extra_body={"reasoning_effort": "none", "keep_alive": "30m"})
    return with_backup(prompt, local, key, online_address, whole=True, temperature=0, max_tokens=700, model_kwargs=form(strict(shape), strict=True))


def ask(chain, instructions, message, stop=None):
    """Read the answer while the AI writes it. stop(text) may end it early, and gives the answer to use instead."""
    text, words = "", chain.stream({"instructions": instructions, "message": message})
    try:
        for piece in words:
            text += piece.content
            early = stop(text) if stop else None
            if early is not None:
                words.close()  # the AI stops writing
                try:
                    return {"facts": early["facts"], "question": json.loads(text)["question"]}  # it had finished already, so nothing is left to read
                except (ValueError, KeyError, TypeError):
                    return early
        return json.loads(text)
    except OpenAIError as error:  # the agent knows what to do when the AI is down
        raise OSError("The AI did not answer") from error


def about():
    """For the pages: which AI reads the messages?"""
    return {"online": bool(KEY), "name": "Groq" if KEY else ""}
