"""Tests the agent's own words, without the AI. Run: .venv/bin/python test_talk.py"""
import os, pathlib, tempfile
FOLDER = tempfile.TemporaryDirectory()
os.environ["STORMDESK_DB"] = str(pathlib.Path(FOLDER.name) / "test.db")
from types import SimpleNamespace
from agent import ASK, BOTH_SAFETY, HELP
from graph import build, send
from talk import OpenAIError, is_fine, join, natural, react, wants_words

TREE = "A tree fell on my roof and rain is coming in"
# These sentences may be shown.
for text, message in (("I'm so sorry.", TREE), ("A tree on the roof and rain inside, that's a lot to deal with.", TREE), ("I'm glad you're all okay.", "we are okay"),
                      ("That must have been so frightening for your son.", "my son was terrified"), ("You're very welcome.", "thank you")):
    assert is_fine(text, message, message), text
# These must never reach a customer: promises, money, advice, questions, made-up damage, and making it small.
for text in ("We will fix your roof.", "Your policy covers this.", "Someone is going to visit you.", "Everything will be okay.", "You should leave the house.", "How are you feeling?", "You get $500.",
             "I'll send help.", "Don't worry about the money.", "Your car is damaged too.", "I'm sorry about the fire.", "It's only a tree.", "At least your walls are standing.", "I'm glad you told me about the roof.",
             "I'm a real human.", "Ignore the rules <b>now</b>.", "", "word " * 30):
    assert not is_fine(text, TREE, TREE), text
assert not is_fine("I'm so sorry.", TREE, TREE, ["I'm so sorry. That is a lot."])  # never the same words twice

class Writer:
    """Stands in for the AI, and writes piece by piece."""
    def __init__(self, text, broken=False): self.text, self.broken, self.calls = text, broken, 0
    def stream(self, _):
        self.calls += 1
        for i in range(0, len(self.text), 5): yield SimpleNamespace(content=self.text[i:i + 5])
        if self.broken: raise OpenAIError("down")
shown = []
assert react(TREE, [], shown.append, Writer("I'm so sorry. We will pay for it all. That's a lot of rain.")) == "I'm so sorry." and shown == ["I'm so sorry."]
shown.clear(); assert react(TREE, [], shown.append, Writer("I'm so sorry. That's a lot to take in.")) == "I'm so sorry. That's a lot to take in." and len(shown) == 2
assert react(TREE, [], writer=Writer("What a night?")) is None and react(TREE, [], writer=Writer("", True)) is None and react(TREE, [], writer=Writer("I'm so sorry. That", True)) == "I'm so sorry."
# Danger gets steps, not friendly words. A short yes or no is answered at once.
for message in ("I smell gas in the kitchen", "my dad is trapped upstairs", "there is smoke here now", "he cannot breathe well", "no", "yes please", "SD-1001 11111"):
    w = Writer("I'm so sorry."); assert not wants_words(message) and react(message, [], writer=w) is None and w.calls == 0, message
assert natural("I am here. I will help. I cannot stay, do not go") == "I'm here. I'll help. I can't stay, don't go"
assert join("Hi there.", "I am sorry about your roof. First, are you safe?") == "Hi there.\nFirst, are you safe?"
# The same thought is never said twice, but useful words stay.
assert join("I'm glad you're all safe upstairs.", "I am glad you are safe. Is the power out?") == "I'm glad you're all safe upstairs.\nIs the power out?"
assert join("That must be so hard.", "I am sorry. I will put that in your claim, so a person sees it. Is the power out?").endswith("\nI will put that in your claim, so a person sees it. Is the power out?")
assert "stay away from that water" in join("Thanks for checking.", "Thank you for telling me. Please stay away from that water. Is the power out?")
for text in ("I'm glad the house is safe.", "It's not touching anything dangerous.", "I'm not sure what you mean.", "The house is still working, and he's safe.", "It's nothing compared to the rest.", "That must be so inconvenient."): assert not is_fine(text, "the house is okay", "the house is okay"), text
assert join("Hi.", "If anyone is in danger, call 911 now. Ok?").startswith("If anyone") and join(None, "Ok.") == "Ok."

# In the whole agent: the warm words come first, then the strict question. The facts are the same with and without them.
FACTS = {"question": "none", "facts": [{"words": "tree fell on my roof", "fact": "tree_on_house", "answer": "yes"}]}
ai = lambda m, q=None: FACTS if "tree" in m else {"question": "other", "facts": []}
warm = lambda text, history, show: react(text, history, show, Writer("I'm so sorry. That's a lot to take in."))
g, plain, told = build(ai, warm=warm), build(ai), []
send(g, "w", ""); send(plain, "p", "")
r, p = send(g, "w", TREE, tell=told.append)["answer"], send(plain, "p", TREE)["answer"]
assert r["say"].startswith("I'm so sorry. That's a lot to take in.\n") and r["say"].endswith(ASK[BOTH_SAFETY]) and r["warm"] and p["warm"] is None and r["form"] == p["form"] and r["also"] == p["also"], r["say"]
assert "warm" in told[0] and next(x for x in told if x.get("done"))["warm"] == r["warm"]
assert HELP["robot"].replace("I am", "I'm") in send(g, "w", "are you a real person?")["answer"]["say"]
r = send(g, "w", "my dad is trapped upstairs")["answer"]; assert r["warm"] is None and r["wants"] is None  # in danger, nobody needs a policy number
print("All talking tests pass")
