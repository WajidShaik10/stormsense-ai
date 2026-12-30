"""Langfuse: a record of what the agent did, step by step, and how long it took.

It is off until langfuse.env has keys. When it is on, Langfuse gets:
- the name and time of every step
- the text of the AI step only, with policy numbers, ZIP codes, emails and phone numbers hidden
The saved chat, the policy and the claim are never sent. Names inside a message are not hidden: use made-up customers only.
"""
import pathlib
import re

FILE = pathlib.Path(__file__).with_name("langfuse.env")
HIDE = [(r"\bS\W{0,2}D\W{0,3}\d{4}\b", "[policy]"), (r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]"),
        (r"(?<!\d)(\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)", "[phone]"), (r"(?<!\d)\d{5}(-\d{4})?(?!\d)", "[zip]")]
TEXT = ("input", "output")


def hide(text):
    for pattern, name in HIDE:
        text = re.sub(pattern, name, text, flags=re.I)
    return text


def protect(*, params):
    """Runs just before anything is sent. If it breaks, Langfuse sends nothing."""
    from langfuse.types import MaskOtelSpansResult, OtelSpanPatch
    patches = {}
    for key, span in params.spans.items():
        is_ai = span.attributes.get("langfuse.observation.type") == "generation"
        drop, change = [], {}
        for name, value in span.attributes.items():
            last = name.rsplit(".", 1)[-1]
            if last in TEXT and not (is_ai and name.startswith("langfuse.observation.")):
                drop.append(name)
            elif isinstance(value, str) and last in (*TEXT, "status_message") and hide(value) != value:
                change[name] = hide(value)
        patches[key] = OtelSpanPatch(delete_attributes=tuple(drop), set_attributes=change)
    return MaskOtelSpansResult(span_patches=patches)


def read_keys(file):
    """Lines like LANGFUSE_PUBLIC_KEY=pk-... Returns None if a key is missing."""
    try:
        lines = [line.split("=", 1) for line in file.read_text().splitlines() if "=" in line and not line.lstrip().startswith("#")]
    except OSError:
        return None
    keys = {k.strip(): v.strip().strip("\"'") for k, v in lines}
    public, secret, address = (keys.get("LANGFUSE_" + n, "") for n in ("PUBLIC_KEY", "SECRET_KEY", "BASE_URL"))
    if not public or not secret:
        return None
    if not re.match(r"https://|http://(127\.0\.0\.1|localhost)(:|/|$)", address):
        raise ValueError("LANGFUSE_BASE_URL must start with https://")
    return public, secret, address


def start(file=FILE):
    """Returns the callbacks for LangGraph: one if Langfuse is on, none if it is off."""
    try:
        keys = read_keys(file)
        if not keys:
            print("Langfuse is off. To switch it on, put your keys in langfuse.env", flush=True)
            return []
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler
        Langfuse(public_key=keys[0], secret_key=keys[1], base_url=keys[2], mask_otel_spans=protect)
        print("Langfuse is on. Use made-up customers only.", flush=True)
        return [CallbackHandler(public_key=keys[0])]
    except Exception as error:  # the agent must work without Langfuse
        print(f"Langfuse did not start: {type(error).__name__}. The agent works without it.", flush=True)
        return []
