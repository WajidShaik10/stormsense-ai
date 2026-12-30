"""Tests the conversations with a pretend AI, through the real graph. Run: python3 test_agent.py"""
import os, pathlib, tempfile
FOLDER = tempfile.TemporaryDirectory()  # never the real database
os.environ["STORMDESK_DB"] = str(pathlib.Path(FOLDER.name) / "test.db")
from graph import build, load, send
from agent import *
from talk import natural
from agent import Chat as RealChat
from langgraph.checkpoint.memory import InMemorySaver


class Chat:
    """Sends messages through the graph. Between messages, only the saved state is kept."""
    def __init__(self, ai):
        self.find, self.quote = find_policy, None
        self.graph = build(ai, lambda n, z: self.find(n, z), lambda *a: None, lambda key: self.quote, InMemorySaver())
        send(self.graph, "t", "")

    def reply(self, text):
        return send(self.graph, "t", text)["answer"]

    def __getattr__(self, name):  # facts, stage, pending and so on
        return getattr(RealChat.unpack(load(self.graph, "t")["chat"]), name)


KIND = "That sounds very hard for your family"
def form(problems=(), question="none", kind_words=KIND, **facts):
    return {"question": question, "kind_words": kind_words, "facts":
            [{"words": q, "fact": n, "answer": a} for n, (q, a) in facts.items()] +
            [{"words": q, "fact": p, "answer": "yes" if h else "no"} for q, p, h in problems]}
def chat(*forms):
    todo = list(forms)
    return Chat(lambda m, q=None: todo.pop(0))
def talk(c, *messages):
    for m in messages: r = c.reply(m)
    return r
def confirm(c, *messages):
    r = talk(c, *messages)
    assert c.stage == "confirm", (c.stage, c.pending, r["say"])
    return r

TREE = form([("carpet is ruined", "wet_carpet_or_floor", True), ("tree hit the roof", "tree_on_house", True)])
HELLO = "My carpet is ruined and a tree hit the roof"

# A full talk: kind words, few questions, policy lookup, answer from the policy.
c = chat(TREE); r = c.reply(HELLO)
assert r["say"].startswith("I'm sorry about ") and r["say"].endswith(ASK[BOTH_SAFETY])
r = c.reply("no"); assert r["say"].endswith(ASK["water_near_electrics"])
r = c.reply("no"); assert r["say"].endswith(ASK["destroyed"])
r = confirm(c, "no")  # three questions, not eight
r = c.reply("yes"); assert natural(ASK_POLICY) in r["say"]
r = c.reply("SD-1001, 11111"); assert r["done"] and r["policy"]["name"] == "Ana Rivera"
assert "covers wind" in r["say"] and "$1,000" in r["say"] and "hotel" not in r["say"], r["say"]
assert [x["who"] for x in r["log"]][-2:] == ["Tool", "Rules"] and not any("wind cover" in n for n in r["result"]["notes"])
# The hotel line only shows when they cannot stay. Sleeping there or not is already known here.
c = chat(form([("tree fell on it", "tree_on_house", True)], cannot_sleep_there=("cannot stay", "yes")))
r = talk(c, "tree fell on it, cannot stay", "no", "no", "no", "yes", "sd 1001 zip 11111"); assert "up to $3,000" in r["say"]
# No wind cover, an old policy, and no hotel help. Never a final no.
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "SD-1004 44444"); assert "not a final answer" in r["say"] and "$" not in r["say"]
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "SD-1003 33333"); assert "problem with the dates" in r["say"] and "$" not in r["say"]
# Number and ZIP in two messages. A wrong pair never says which part was wrong. Three tries, then a person.
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "SD-1002"); assert "ZIP" in r["say"]
r = c.reply("22222"); assert r["policy"]["number"] == "SD-1002"
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "SD-1001 22222"); one = r["say"]; assert not r["policy"]
r = c.reply("SD-9999 11111"); assert r["say"] == one.replace("SD-1001 and", "SD-9999 and").replace("22222", "11111") and not r["done"]
r = c.reply("SD-1001 33333"); assert r["done"] and "person will check it with you" in r["say"]
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "Skip"); assert r["done"] and not r["policy"]
# The policy in the first message is used, and not asked again.
c = chat(TREE); r = talk(c, HELLO + ". Policy SD-1001, 11111", "no", "no", "no", "yes"); assert r["done"] and r["policy"]
# Questions are answered from the policy, at any time.
c = chat(TREE, form(question="hotel"), form(question="hotel"), form(question="amount"), form(question="other"))
r = talk(c, HELLO, "do you pay for a hotel?"); assert "when I have your policy" in r["say"] and r["say"].endswith(ASK[BOTH_SAFETY])
r = talk(c, "no", "no", "no", "yes", "SD-1001 11111", "is a hotel paid?"); assert "$3,000" in r["say"]
assert "can't tell you the amount" in c.reply("how much do I get?")["say"] and "person will answer" in c.reply("do you like dogs?")["say"]
c = chat(TREE, form(question="amount")); talk(c, HELLO, "no", "no", "no", "yes", "skip"); c.quote = "A person approved it"
assert c.reply("how much do I get?")["say"] == "A person approved it"
# News after the end still counts, and danger always comes first.
c = chat(TREE, form(fire_or_gas=("smell gas", "yes"))); talk(c, HELLO, "no", "no", "no", "yes", "skip")
r = c.reply("now I smell gas"); assert r["result"]["result"] == SAFETY and "leaves the house" in r["say"]
# The AI may raise an alarm, but not cancel one. A yes to the safety question covers both.
r = chat(form(fire_or_gas=("smell gas", "yes"))).reply("I smell gas"); assert r["done"] and "leaves the house" in r["say"]
c = chat(form(in_danger=("we are fine", "no"))); assert c.reply("we are fine")["say"].endswith(ASK[BOTH_SAFETY])
r = talk(chat(form()), "help", "yes"); assert "Call 911" in r["say"] and "leaves the house" in r["say"]
c = chat(form(), form(in_danger=("all ok", "no"))); r = talk(c, "hello", "we are all ok"); assert r["say"].endswith(ASK["fire_or_gas"])
# Danger without clear words: give the 911 advice and ask. Clear words: act at once.
c = chat(form(in_danger=("it is very bad", "yes"))); r = c.reply("it is very bad")
assert r["say"] == "If anyone is in danger, call 911 now. " + ASK[BOTH_SAFETY] and not r["done"]
assert c.reply("no")["say"].endswith(ASK["water_near_electrics"])
c = chat(form(), form(in_danger=("dad does not wake", "yes"))); r = talk(c, "hi", "no", "dad does not wake")
assert r["say"] == "If anyone is in danger, call 911 now. " + ASK["in_danger"], r["say"]
r = chat(form(in_danger=("dad is trapped", "yes"))).reply("dad is trapped"); assert r["done"] and "Call 911 now" in r["say"]
assert read_form(form(in_danger=("We can't live here", "yes"))["facts"], "We can't live here")[0] == {"cannot_sleep_there": "yes"}
# After the danger, the claim can go on. Water with the power on is checked again.
r = talk(c, "yes"); assert r["buttons"] == ["We are safe now"]
r = c.reply("We are safe now"); assert not r["done"] and "glad you are safe" in r["say"] and c.pending == "water_near_electrics"
c = chat(form()); r = talk(c, "water", "no", "yes", "no", "We are safe now"); assert r["say"].endswith(ASK["power_out"])
assert c.reply("no")["result"]["result"] == SAFETY
# Made-up proof is thrown away. A guess about power without power words too.
c = chat(form(destroyed=("house is gone", "yes"), power_out=("it is dark", "yes"))); c.reply("it is dark and wet"); assert not c.facts
# Not sure twice about safety: simpler words, then a person right away.
c = chat(form()); r = talk(c, "help", "not sure"); assert r["say"].endswith(SIMPLER[BOTH_SAFETY])
r = c.reply("I don't know"); assert r["done"] and r["result"]["result"] == "Ask a person" and "911" in r["say"]
# Water near electrics: ask about the power at once. Power on is danger.
c = chat(form()); r = talk(c, "water", "no", "yes"); assert r["say"].endswith(ASK["power_out"])
r = c.reply("no"); assert r["result"]["result"] == SAFETY
# Fixing a mistake.
c = chat(form([("tree fell", "tree_on_house", True)]), form([("not on the house", "tree_on_house", False)]))
confirm(c, "tree fell", "no", "no", "no"); r = talk(c, "No", "it is not on the house"); assert not c.also and c.pending == "cannot_sleep_there"
# The AI is down: the short questions still work.
def down(m, q=None): raise OSError
c = Chat(down); r = c.reply("water everywhere"); assert "could not read" in r["say"] and c.pending == BOTH_SAFETY
r = confirm(c, "no", "no", "no", "no", "no", "3 feet"); r = talk(c, "yes", "skip"); assert r["result"]["result"] == "Moderate Loss"
# The kind sentence comes from the facts, and it never promises anything.
assert kind({}, {}) == "I am sorry this happened to your home." and kind({"destroyed": "yes"}, {"mold": "x"}) == "I am so sorry you lost your home."
assert kind({"water_feet": 2}, {"tree_on_house": "x", "mold": "x"}) == "I am sorry about the water in your home and the tree on your house."
assert set(SORRY_ABOUT) >= set(ALSO) - {"no_water_or_toilet", "heating_or_cooling_wet"}
# The alarm wins if the AI says both. Water alone is not an electric alarm.
assert read_form(form(water_near_electrics=("water in kitchen", "yes"))["facts"], "water in kitchen")[0] == {}
two = form(in_danger=("dad is hurt", "yes"))["facts"] + form(in_danger=("we are ok", "no"))["facts"]
assert read_form(two, "dad is hurt but we are ok", ("in_danger",))[0] == {"in_danger": "yes"}
# A "no" that nobody said is thrown away, so the agent still asks.
hi = "Hello, I want to make a claim"
assert read_form(form(**{n: (hi, "no") for n in [*MUST_ASK, "water_depth"]})["facts"], hi)[0] == {}
ok = "we can stay, the lights work and it is dry inside"
assert read_form(form(**{n: (ok, "no") for n in [*MUST_ASK, "water_depth"]})["facts"], ok)[0] == {"power_out": "no", "cannot_sleep_there": "no", "water_feet": 0}
# Depth in words, and policy details.
for text, want in {"3 feet of water": 3, "two feet": 2, "6 inches": .5, "up to my knees": 2, "2-3 feet": 3, "1.5 ft": 1.5,
                   "a foot of water": 1, "two and a half feet": 2.5, "a couple of feet": 2, "waist deep": 3, "lots of water": None}.items():
    assert feet(text) == want, (text, feet(text))
for text, want in {"3": 3, "0": 0, "none": 0, "about 2": 2, "two": 2, "no idea": None, "yeah": None, "someone": None,
                   "maybe 1.5": 1.5, "half": None, "-3": None}.items():
    assert feet(text, True) == want, (text, feet(text, True))
for text, want in {"SD-1001 11111": ("SD-1001", "11111"), "sd1001": ("SD-1001", None), "zip 22222": (None, "22222"),
                   "I have 3 feet of water": (None, None), "123456": (None, None)}.items():
    assert read_details(text) == want, text
for text in ("SD - 1001 11111", "SD-1001,11111", "sd 1001 zip 11111", "SD – 1001 and 11111", "S.D. 1001 / 11111", "sd#1001 11111-2222",
             "11111 SD - 1001", "SD -1001\n11111", "my policy is SD - 1001 and my zip code is 11111"):
    assert read_details(text) == ("SD-1001", "11111"), text
assert read_details("1001 11111", True) == ("SD-1001", "11111") and read_details("1001", True) == ("SD-1001", None)
assert read_details("11111-2222", True) == (None, "11111") and read_details("the storm in 2026 broke it") == (None, None)
c = chat(TREE); r = talk(c, HELLO, "no", "no", "no", "yes", "SD - 1001"); assert r["say"] == "Thank you. And what is your ZIP code? It has 5 digits." and r["wants"] == "zip"
assert c.reply("11111")["policy"]["name"] == "Ana Rivera"
# The policy tool is down: say so, do not blame the caller, and pass it to a person. It works again later.
def broken(n, z): raise ToolDown("down")
c = chat(TREE, form()); c.find = broken; r = talk(c, HELLO, "no", "no", "no", "yes", "SD-1001 11111")
assert r["done"] and "can't open the policy system" in r["say"] and "match" not in r["say"] and "did not answer" in str(r["log"])
c.find = find_policy; r = c.reply("SD-1001 11111"); assert r["policy"]["name"] == "Ana Rivera" and "found your policy" in r["say"]
c = chat(TREE); c.find = broken; r = talk(c, HELLO + " SD-1001 11111", "no", "no", "no", "yes"); assert r["done"] and "can't open" in r["say"]
# The real AI call, with nothing at that address, and with a server that sends nonsense. The agent still works.
import http.server, threading
from langsmith.utils import tracing_is_enabled
from model import make_chain
class Bad(http.server.BaseHTTPRequestHandler):
    code, body, seen = 200, b"", {}
    def do_POST(self):
        Bad.seen = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(Bad.code); self.send_header("Content-Type", "text/event-stream" if Bad.body.startswith(b"data") else "application/json"); self.end_headers(); self.wfile.write(Bad.body)
    def log_message(self, *a): pass
web = http.server.HTTPServer(("127.0.0.1", 0), Bad); threading.Thread(target=web.serve_forever, daemon=True).start()
def reply(content): return b"".join(b"data: " + json.dumps({"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "finish_reason": end, "delta": {"role": "assistant", "content": text}}]}).encode() + b"\n\n" for text, end in ((content, None), ("", "stop"))) + b"data: [DONE]\n\n"
def try_ai(address, text="a tree {fell} on it"):
    chain = make_chain(shape(), address)
    return Chat(lambda m, q=None: ask(chain, INSTRUCTIONS, m)).reply(text)
assert not tracing_is_enabled() and "could not read" in try_ai("http://127.0.0.1:9/v1")["say"]
here = f"http://127.0.0.1:{web.server_port}/v1"
for Bad.code, Bad.body in ((500, b"{}"), (404, b'{"error":{"message":"model not found"}}'), (200, reply('{"facts": [')), (200, reply("")), (200, reply("[]")), (200, reply('{"facts": 5, "question": "none", "kind_words": ""}'))):
    r = try_ai(here); assert "could not read" in r["say"] and ASK[BOTH_SAFETY] in r["say"], (Bad.code, Bad.body, r["say"])
Bad.code, Bad.body = 200, reply(json.dumps(form([("tree {fell}", "tree_on_house", True)]))); r = try_ai(here)
assert r["also"] and Bad.seen["messages"][1]["content"] == "a tree {fell} on it" and Bad.seen["temperature"] == 0 and Bad.seen["keep_alive"] == "30m"
print("All conversation tests pass")

# A caller who speaks in broken English. The AI once gave these wrong answers.
roof = form([("The roof has been broken, so the rain is coming inside the rooms.", "roof_leak", True)])
wrong = "How long will it take until a human calls me back?"
confused = {"question": "none", "kind_words": "", "facts": [{"words": wrong, "fact": n, "answer": "no"} for n in [*MUST_ASK, "water_depth", "roof_leak", "tree_on_house"]]}
assert read_form(confused["facts"], wrong)[:1] == ({},) and not read_form(confused["facts"], wrong)[3]
assert read_form(confused["facts"], wrong, ("in_danger", "fire_or_gas"))[0] == {}  # a question is never "no danger"
assert topic_of(wrong) == "time" and topic_of("When it rained we lost the roof") == "none"
for words, want in {"The home is not destroyed, the roof is leaking.": "no", "The house is still standing": "no", "It is destroyed": None, "I do not know if it is destroyed": None}.items():
    assert read_form([], words)[0].get("destroyed") == want, words
assert read_form([], "The garden wall has been damaged so it's just a small bit of damage.", ("destroyed",))[0] == {"destroyed": "no"}
assert read_form([], "Yes, walls fell and there is little left", ("destroyed",))[0] == {}
assert "fence_or_shed" in read_form([], "I mean, the garden wall has been fallen down.")[2]
for words, want in {"No, it is only a one feet of water, so it's fine.": 1, "there's like two feet of water in here": 2, "it is not 3 feet of water": None, "we are 5 feet from the water": None, "about six inches deep": .5}.items():
    assert read_form([], words)[0].get("water_feet") == want, (words, read_form([], words)[0])
# A correction that we do not understand: ask it as yes or no, then a person reads it. Never the same words twice.
c = chat(roof, *[form() for _ in range(9)]); r = talk(c, "The roof has been broken, so the rain is coming inside the rooms.", "no", "no", "hmm", "hmm", "yes", "no")
said = [r["say"]]; assert "not sure" in said[0] and "You can't sleep there" in said[0], said
for words in ("that is wrong", "that is wrong", "that is wrong", "that is wrong"):
    said.append(c.reply(words)["say"]); assert said[-1] != said[-2], said[-1]
assert any("yes or no" in s for s in said), said
c = chat(TREE, TREE); r = talk(c, HELLO, "no", "no", "no"); assert "Is this right" in r["say"]
r = c.reply(HELLO); assert r["say"].startswith("Yes, I have that. ") and "policy number" in r["say"], r["say"]
for words, want in {"There is three feet of water downstairs and it's above the outlets.": "yes", "water got into the fuse box": "yes", "the water is touching the wires": "yes", "The water is not near any outlets": None,
                    "it's below the outlets, the water": None, "the water isn't touching any of the sockets": None, "what if water reaches the outlets": None, "water in the kitchen": None, "A tree fell over the wires": None}.items():
    assert read_form([], words)[0].get("water_near_electrics") == want, (words, read_form([], words)[0])
print("The broken English call passes")

# A caller who gives the numbers in pieces and asks for a hotel.
hotel = "Can you just arrange a hotel for us tonight because we can't able to sleep or stay here?"
sleep = form([("we can't able to sleep or stay here", "cannot_sleep_there", "yes")], "hotel", "I am sorry this happened to your home.")
def second(): 
    c = chat(TREE, *[form() for _ in range(9)]); r = talk(c, HELLO, "no", "no", "no", "yes"); assert r["wants"] == "policy", r["say"]
    return c
c = second(); r = talk(c, "SD-1001", "05555"); assert "don't match" in r["say"] and r["wants"] == "policy"
r = c.reply("1001"); assert r["wants"] == "zip"
r = c.reply("1111"); assert "5 digits" in r["say"] and r["wants"] == "zip" and c.number == "SD-1001", r["say"]
r = c.reply("11111"); assert r["policy"] and r["done"] and r["wants"] is None, r["say"]
c = second(); r = talk(c, "11111"); assert r["wants"] == "policy"
r = c.reply("1001"); assert r["policy"], r["say"]
c = second(); r = c.reply("I typed the policy number."); assert not r["done"] and "What is your policy number" in r["say"], r["say"]
# The claim is saved without a policy. Then the caller asks for a hotel and gives the number after all.
c = chat(TREE, sleep, *[form() for _ in range(9)]); r = talk(c, HELLO, "no", "no", "no", "yes", "skip"); assert r["done"] and not r["policy"]
r = c.reply(hotel); assert r["done"] and "place to sleep" in r["say"] and "policy number" in r["say"] and "Is this right" not in r["say"], r["say"]
r = c.reply("I can say my policy number."); assert "What is your policy number" in r["say"], r["say"]
r = c.reply("1001"); assert r["wants"] == "zip", r["say"]
r = c.reply("11111"); assert r["policy"] and "found your policy" in r["say"], r["say"]
assert read_form([], "Oh no, it's not reaching anything. The water is just one feet.")[0].get("water_feet") == 1
assert read_form([], "the water is 5 feet away")[0].get("water_feet") is None
print("Gives the numbers in pieces passes")

# "Damaged" is not "gone". The agent asks, once.
def roof_words(words, quote): return set(read_form([{"words": quote, "fact": "part_of_roof_gone", "answer": "yes"}], words)[2])
for words in ("the roof is damaged", "The roof has been damaged", "my roof got really damaged", "there is damage to the roof"):
    assert roof_words(words, words) == {"roof_damaged"} == set(read_form([], words)[2]), words
for words in ("half of the roof is gone", "there is a hole in the roof", "the wind ripped the roof", "I can see the sky through the roof", "part of the roof is damaged and missing"):
    assert roof_words(words, words) == {"part_of_roof_gone"}, words
for words in ("the roof is not damaged", "the roof isn't damaged"): assert not read_form([], words)[2], words
HURT = form([("the roof is damaged", "part_of_roof_gone", True)])
def roof(*say):
    c = chat(HURT, *[form() for _ in range(9)]); r = c.reply("the roof is damaged")
    for _ in range(8): r = r if ASK["roof_open"] in r["say"] else c.reply("no")
    assert r["say"].endswith(ASK["roof_open"]) and "Yes" in r["buttons"], r["say"]
    return c, talk(c, *say)
c, r = roof("yes"); assert set(c.also) == {"part_of_roof_gone"} and "Part of the roof is gone" in r["say"], r["say"]
c, r = roof("Yes, a small piece"); assert set(c.also) == {"part_of_roof_gone"}
for words in ("no", "not sure", "hmm"):
    c, r = roof(words); assert set(c.also) == {"roof_damaged"} and "The roof is damaged" in r["say"] and "Is this right" in r["say"], (words, r["say"])
c, r = roof("no", "yes", "skip"); assert r["done"] and r["result"]["result"] == "Moderate Loss", r["result"]
# Clear words need no AI. "Everybody is fine" says nothing about fire, so we still ask that.
def no_ai(*a): raise AssertionError("the AI was asked")
for words in ("All of us is safe.", "Yes, we're all safe", "Everybody is fine"):
    c = Chat(lambda m, q=None: TREE if m == HELLO else no_ai()); c.reply(HELLO); r = c.reply(words)
    assert c.facts["in_danger"] == "no" and "fire_or_gas" not in c.facts and r["say"].endswith(ASK["fire_or_gas"]), r["say"]
assert not any(ALL_SAFE.fullmatch(x) for x in ("we are not safe", "everyone is safe but dad is hurt", "is everyone safe", "we are fine except mom"))
print("The roof question passes")

# The AI goes down its list with "no": stop after three, but never before the fact we asked about, and never lose a yes.
def writes(*items): return '{"facts": [' + ", ".join(json.dumps({"words": w, "fact": f, "answer": a}) for w, f, a in items)
three = [("When?", n, "no") for n in ("in_danger", "fire_or_gas", "power_out")]
assert no_list(writes(*three[:2])) is None and no_list(writes(*three)[:-3]) is None and no_list(writes(*three))["facts"] == []
assert no_list(writes(*three), ("destroyed",)) is None and [i["fact"] for i in no_list(writes(*three, ("When?", "destroyed", "no")), ("destroyed",))["facts"]] == ["destroyed"]
assert [i["fact"] for i in no_list(writes(("two windows broke", "windows_or_doors_broken", "yes"), *three))["facts"]] == ["windows_or_doors_broken"]
assert no_list(writes(("a", "in_danger", "no"), ("b", "fire_or_gas", "no"), ("c", "power_out", "no"))) is None  # three different answers are real answers
unsure = [("I am not sure", n, "dont_know") for n in ("in_danger", "fire_or_gas", "power_out")]
assert no_list(writes(*unsure))["facts"] == [] and [i["fact"] for i in no_list(writes(*unsure), ("in_danger", "fire_or_gas"))["facts"]] == ["in_danger", "fire_or_gas"]
assert no_list(writes(*[("x", n, "yes") for n in ("mold", "wet_walls", "roof_leak")])) is None
import agent as agent_file
real_ask, reads = agent_file.ask, []
def fake_ask(chain, instructions, message, stop=None):
    reads.append(message)
    if len(reads) == 1:
        return no_list(writes(("The wind broke three windows", "windows_or_doors_broken", "yes"), *[("The wind broke", n, "no") for n in ("in_danger", "fire_or_gas", "power_out")]))
    return {"facts": [{"words": "the shed is gone", "fact": "windows_or_doors_broken", "answer": "no"}, {"words": "the shed is gone", "fact": "fence_or_shed", "answer": "yes"}], "question": "none"}
agent_file.ask = fake_ask
a = agent_file.ask_ai("The wind broke three windows and the shed is gone. When is somebody coming?")
assert [(i["fact"], i["answer"]) for i in a["facts"]] == [("windows_or_doors_broken", "yes"), ("fence_or_shed", "yes")] and a["question"] == "time" and len(reads) == 2, a
agent_file.ask = real_ask
print("Stopping the useless list passes")

# The page sees each fact while the AI writes, once, and only with real proof.
told, first, more = [], writes(("tree on my roof", "tree_on_house", "yes")), writes(("tree on my roof", "tree_on_house", "yes"), ("the power is out", "power_out", "yes"), ("two feet of water", "water_depth", "yes"))
agent_file.TELL.set(told.append); agent_file.SHOWN.set(set())
for text in (first[:-4], first, first, more):
    agent_file.show_facts(text, "There is a tree on my roof and two feet of water", ())
assert [x["words"] for x in told] == ["tree on my roof", "two feet of water"], told
agent_file.TELL.set(None)
print("Showing facts live passes")

# The AI once missed the rain in a real chat, so code sees it too.
def rain(message):
    facts, proof, add = {}, {}, {}
    agent_file.double_check(message, facts, proof, add, ())
    return "roof_leak" in add
for words in ("A tree fallen on our roof and the roof is damaged and it is raining inside", "rain is coming in", "it's raining inside the house", "rain came through the ceiling", "the rain is pouring in here"):
    assert rain(words), words
for words in ("it is not raining inside", "rain isn't coming in", "it is raining in our area", "it's raining in the garden", "we had a lot of rain", "it was raining in the morning", "is it bad if rain comes in"):
    assert not rain(words), words
print("Seeing the rain passes")

# Smoke at the fuse box is not water at the fuse box. But if we asked about it, or the words talk about water, it stays.
def electric(message, pending=()):
    facts = {"water_near_electrics": "yes"}
    agent_file.double_check(message, facts, dict(facts), {}, pending)
    return "water_near_electrics" in facts
assert not electric("smoke is coming out of the fuse box!!") and electric("the river is at the plugs") and electric("it's over the outlets") and electric("yes the fuse box", ("water_near_electrics",))
print("Water near the electrics passes")

# A clear answer to our own safety question is understood, even if the AI misses it. Anything unclear is asked again.
def danger(message, pending=("in_danger", "fire_or_gas")):
    facts = {}
    agent_file.double_check(message, facts, {}, {}, pending)
    return facts.get("in_danger"), "fire_or_gas" in facts
for words in ("No, he is okay right now, he has a battery.", "No no, we're fine.", "Nope, my dad is ok", "no we are all safe upstairs"):
    assert danger(words) == ("no", True) and danger(words, ("in_danger",)) == ("no", False) and danger(words, ()) == (None, False), words
for words in ("No, he is okay but he is dizzy", "No, he is not okay", "we think he is fine", "No, he is okay, but trapped upstairs", "No, he is ok until the battery is empty", "He is okay I guess", "no she isn't good", "No, he is fine, he cannot breathe well"):
    assert danger(words)[0] is None, words
print("A clear safe answer passes")
for words, meaning in (("No, nothing like that.", "no"), ("no no, not at all", "no"), ("Nope, thank God", "no"), ("No, there's nothing like that.", "no"), ("No, there is nothing like that", "no"), ("No, I don't see anything like that.", "no"), ("No, we don't have anything like that", "no"), ("Yes, it is.", "yes"), ("yeah, that's right", "yes")):
    assert agent_file.short(agent_file.plain(words)) == meaning, words
for words in ("no water at the plugs but smoke", "yes and my dad is trapped", "nothing works", "not sure", "no power"):
    assert agent_file.short(agent_file.plain(words)) not in ("yes", "no"), words
print("Short answers pass")

# Calls once ended too early, because the agent did not understand these.
for words in ("No, I can't see anything like that, but the roof is damaged.", "No, there's nothing like that.", "There's nothing like that, only the fence fell", "I don't smell anything like that and the carpet is wet"):
    assert danger(words) == ("no", True) and danger(words, ()) == (None, False), words
for words in ("No, nothing like that, but my dad is trapped", "There is nothing like that but I smell gas", "No, I don't see anything like that but my mom is dizzy", "nothing like that but maybe smoke", "I have never seen anything like that", "nothing like that but he can't get up",
              "No, nothing like that, but my son is not okay", "Is there anything like that?"):
    assert danger(words)[0] is None, words
from graph import build, load, send
quiet = lambda message, question=None: {"facts": [], "question": "none"}
for first in ("No, there's nothing like that.", "No, I can't see anything like that, but the roof is damaged."):
    g = build(ai=quiet); send(g, "real" + first, ""); send(g, "real" + first, "A tree fall on top of our home and..."); reply = send(g, "real" + first, first)["answer"]
    assert not reply["claim"] and "plugs" in reply["say"], reply["say"]
print("Calls do not end too early")

# The first question is about the policy. It helps, but it never stops anybody from telling the story.
from policy_tool import only_details
for words in ("SD-1001 11111", "sd 1001", "My policy number is SD-1001 and my zip code is 11111.", "1001, 11111", "hi, it's SD 1001"): assert only_details(words), words
for words in ("SD-1001 11111 a tree fell on my roof", "My policy is SD-1001 and my dad is trapped", "help", "skip", "since 2019 the roof leaks", ""): assert not only_details(words), words
first = lambda *ai: chat(*ai).reply("")["say"]
c = chat(TREE); r = c.reply("SD-1001 11111"); assert r["say"].startswith("Thank you, Ana. I found your policy.") and "what happened" in r["say"] and r["policy"] and not r["buttons"] and r["wants"] is None
r = talk(c, HELLO, "no", "no", "no"); assert "Is this right" in r["say"]; r = c.reply("yes"); assert r["done"] and r["policy"] and "found your policy" not in r["say"] and "Your policy covers" in r["say"]  # it does not ask again
c = chat(TREE); r = c.reply("SD-1001"); assert "ZIP" in r["say"] and r["wants"] == "zip"; assert "Ana" in c.reply("11111")["say"]
c = chat(TREE); r = c.reply("SD-1001 22222"); assert "do not match" in r["say"] or "don't match" in r["say"]; r = c.reply("SD-1009 11111"); assert "what happened" in r["say"] and not r["buttons"]
r = talk(c, HELLO, "no", "no", "no", "yes"); assert r["done"] and not r["policy"]
c = chat(TREE); r = c.reply("Skip"); assert "what happened" in r["say"]; r = talk(c, HELLO, "no", "no", "no", "yes"); assert r["done"] and not r["policy"]
c = chat(TREE); r = c.reply(HELLO); assert r["say"].endswith(ASK[BOTH_SAFETY])  # a story first is fine, and then the policy comes at the end
c = chat(form(in_danger=("my dad is trapped", "yes"))); r = c.reply("SD-1001 11111 my dad is trapped"); assert r["result"]["result"] == "Safety first"
c = chat(TREE); c.find = broken; r = c.reply("SD-1001 11111"); assert "can't open" in r["say"] and "what happened" in r["say"]
print("The policy question at the start passes")
# One question at a time: first only the policy number, then the ZIP code, then the story.
c = chat(TREE); assert "policy number" in RealChat.HELLO and "ZIP" not in RealChat.HELLO
r = c.reply("SD-1001"); assert r["say"] == "Thank you. And what is your ZIP code? It has 5 digits." and r["wants"] == "zip", r["say"]
r = c.reply("11111"); assert r["policy"] and "found your policy" in r["say"] and "what happened" in r["say"]
c = chat(TREE); r = c.reply("SD-1001 11111"); assert r["policy"]  # both at once is still fine
c = chat(TREE); c.reply("SD-1001"); r = c.reply("skip"); assert "what happened" in r["say"] and not r["policy"]
print("One question at a time passes")
