"""Test calls with the real AI: messy, real speech. Run: .venv/bin/python exam_call.py [how many times]

Each caller answers whatever the agent asks. The exam checks what the agent understood, and that it never repeats itself.
"""
import os, re, sys, tempfile, time
os.environ["STORMDESK_DB"] = os.path.join(tempfile.mkdtemp(), "exam.db")
import damage, voice
from graph import build, load, send
from talk import react

SAFE, WET, GONE, SLEEP, MED, POWER, DEEP, RIGHT, POLICY, ROOF = (
    r"are you safe|in danger|need help right now|smell of gas|rotten eggs", r"plugs, wires|plug sockets", r"destroyed|roof gone", r"sleep there|sleep somewhere",
    r"medical machine|machine to breathe", r"power out\?|lights and the fridge", r"how deep|your ankle", r"Is this right", r"policy number|ZIP code", r"roof missing")
# name, first words, {question: [answers]}, facts we want, problems we want, result
CALLS = [
 ("Speaks in broken English", "The roof has been broken, so the rain is coming inside the rooms.",
  {SAFE: ["Now all of us are safe, so no fire, no gas leakage."], WET: ["No, it is only a one feet of water, so it's not reaching any of the sockets."],
   GONE: ["The garden wall has been damaged so it's just, maybe, a small bit of damage.", "I mean, the garden wall has been fallen down."], SLEEP: ["I don't think we can sleep or stay here."],
   ROOF: ["No, it only leaks."], RIGHT: ["The home is not destroyed, the roof is leaking.", "Yeah."], POLICY: ["SD-1001-05555", "SD-1001, 11111"]},
  {"water_feet": 1, "destroyed": "no", "cannot_sleep_there": "yes"}, {"roof_leak", "fence_or_shed"}, "Major Loss"),
 ("Corrects the agent", "Uh, a tree, a big tree came down on the house last night.",
  {SAFE: ["No no, we're all good, thank God."], WET: ["No, nothing like that."], GONE: ["I'm not sure what you mean."], SLEEP: ["We can sleep here, it's okay."], RIGHT: ["The house is still standing. It is not destroyed.", "Yes, that's right."], POLICY: ["SD1001, my ZIP is 11111."]},
  {"destroyed": "no"}, {"tree_on_house"}, "Major Loss"),
 ("Asks a question first", "Hi, um, there's like two feet of water in my living room, and how long until somebody comes?",
  {SAFE: ["Everybody is fine.", "No, nothing like that."], WET: ["No, it's below the outlets."], GONE: ["No, just the living room."], SLEEP: ["No, we can sleep upstairs."], MED: ["No."], POWER: ["The lights are still on."], RIGHT: ["Correct."], POLICY: ["I don't have it with me."]},
  {"water_feet": 2, "destroyed": "no"}, set(), "Moderate Loss"),
 ("Smells gas", "Hello, I can smell gas in the kitchen and the fence fell down.", {SAFE: ["Yes."]}, {"fire_or_gas": "yes"}, {"fence_or_shed"}, "Safety first"),
 ("Small damage", "It's only the fence, the storm knocked down my fence.",
  {SAFE: ["No, we're okay."], WET: ["No water at all."], GONE: ["No, the house is fine, only the fence."], SLEEP: ["No, we can sleep here."], MED: ["No, nobody."], POWER: ["No, we have power."], DEEP: ["There's no water."], RIGHT: ["Yep."], POLICY: ["SD-1002 22222"]},
  {"destroyed": "no"}, {"fence_or_shed"}, "Minor Loss"),
 ("Talks too much", "So basically, uh, the wind was crazy, and two windows broke, and then the rain came in, so the carpet is all wet now.",
  {SAFE: ["Yeah yeah, we are safe, we are at home, no gas or fire or anything."], WET: ["No, the water is not near any outlets."], GONE: ["No no, the house is standing."], SLEEP: ["No, we can still sleep in the other room."], MED: ["Nope."],
   POWER: ["The power is working."], DEEP: ["Maybe one inch."], RIGHT: ["Yeah, that's right."], POLICY: ["I don't know my policy number."]}, {"destroyed": "no"}, {"windows_or_doors_broken", "wet_carpet_or_floor"}, "Moderate Loss"),
 ("Changes the story", "The roof is leaking.",
  {SAFE: ["No."], WET: ["No."], GONE: ["No."], SLEEP: ["No, it's fine."], MED: ["No."], POWER: ["No."], DEEP: ["Zero."], RIGHT: ["Actually, a tree also fell on the house.", "Yes."], POLICY: ["SD-1004 44444"]}, {"destroyed": "no"}, {"roof_leak", "tree_on_house"}, "Major Loss"),
 ("Medical machine", "We lost power last night and my father uses an oxygen machine.",
  {SAFE: ["No, he is okay right now, he has a battery."], WET: ["No."], GONE: ["No."], SLEEP: ["No."], MED: ["Yes, my father does."], RIGHT: ["Right."], POLICY: ["SD-1001 and 11111"]}, {"needs_power_for_medical": "yes", "power_out": "yes"}, set(), "Major Loss"),
 ("Water at the outlets", "There is three feet of water downstairs and it's above the outlets.",
  {SAFE: ["No, we're upstairs, we're fine.", "No, nothing like that."], POWER: ["Yes, the power is out."], GONE: ["No."], SLEEP: ["No, we can sleep upstairs."], MED: ["No."], RIGHT: ["Yes."], POLICY: ["1002, 22222"]}, {"water_feet": 3, "water_near_electrics": "yes", "power_out": "yes"}, set(), "Moderate Loss"),
 ("Gives the numbers in pieces", "A tree came on the roof and the roof is broken and it's raining inside at the home.",
  {SAFE: ["All of us is safe.", "No"], WET: ["Oh no, it's not reaching anything. The water is just one feet."], GONE: ["Now the garden wall has been fell down."], SLEEP: ["We can't able to sleep here."],
   ROOF: ["No"], RIGHT: ["Yes"], POLICY: ["sp 1001", "1111", "11111"]}, {"water_feet": 1, "destroyed": "no"}, {"tree_on_house", "roof_leak", "fence_or_shed"}, "Major Loss"),
 ("Really destroyed", "The whole house is gone. The roof and the walls are gone. We are at my cousin's place.",
  {SAFE: ["No, we're safe here."], WET: ["I don't know."], GONE: ["Yes."], POWER: ["Yes, no power."], RIGHT: ["Yes."], POLICY: ["SD-1001 11111"]}, {"destroyed": "yes"}, set(), "Severe Loss"),
]


def call(graph, key, first, answers):
    turns, left, text = [], {q: list(a) for q, a in answers.items()}, first
    reply = send(graph, key, "")["answer"]
    for _ in range(16):
        stage = load(graph, key)["chat"]["stage"]
        began = time.time(); reply = send(graph, key, voice.clean(text, stage))["answer"]
        turns.append((text, reply["say"], time.time() - began))
        if reply["done"]:
            break
        last = reply["say"].split("\n")[-1] if RIGHT in reply["say"] else re.split(r"(?<=[.!]) ", reply["say"])
        words = last if isinstance(last, str) else " ".join(last[-3:])
        q = next((q for q in (RIGHT, ROOF, POLICY, DEEP, WET, GONE, SLEEP, MED, POWER, SAFE) if q in left and re.search(q, words, re.I)), None)
        text = (left[q].pop(0) if len(left[q]) > 1 else left[q][0]) if q else "I'm not sure."
    return turns, reply, load(graph, key)


if __name__ == "__main__":
    graph, wrong, total, waits = build(warm=react), 0, 0, []
    only = os.environ.get("ONLY", "")
    for round_ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1):
        for n, (name, first, answers, facts, also, result) in enumerate(c for c in CALLS if re.search(only, c[0])):
            turns, reply, state = call(graph, f"call-{round_}-{n}", first, answers)
            chat, bad = state["chat"], []
            bad += [f"{k} is {chat['facts'].get(k)}, not {v}" for k, v in facts.items() if chat["facts"].get(k) != v]
            bad += [f"missed {p}" for p in also - set(chat["also"])]
            if not reply["done"] or reply["result"]["result"] != result: bad.append(f"result is {reply['result'] and reply['result']['result']}, not {result}")
            waits += [t[2] for t in turns if t[2] > .5]; said = [t[1] for t in turns]; bad += ["said the same thing twice" for a, b in zip(said, said[1:]) if a == b]
            total += 1; wrong += bool(bad)
            print(("WRONG " if bad else "ok    ") + f"{name}: {len(turns)} turns, damage {damage.of_form(reply['form'], reply['also'])['percent']}%, extra {sorted(set(chat['also']) - also)}", *bad, sep="\n        " if bad else "", flush=True)
            if bad or "-v" in sys.argv:
                for a, b, s in turns: print(f"          caller: {a}\n          agent ({s:.0f}s): " + b.replace("\n", " "), flush=True)
    print(f"{total - wrong} of {total} calls are right")
    print(f"When the AI had to read: {sum(waits) / len(waits):.1f} seconds on average, {max(waits):.1f} at most")
