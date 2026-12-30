"""StormSense AI chat agent.

The AI reads a message: which facts and which question. It writes nothing to the customer.
The tool looks up the policy. The rules decide. Plain code connects them and checks the AI.
"""
import contextvars
import json
import re

from decision_tree import ALSO, MUST_ASK, SAFETY, decide
from mcp_client import ToolDown, find_policy
from model import ask, make_chain
from policy_tool import cover_answers, explain, only_details, read_details

SAFETY_FACTS = ("in_danger", "fire_or_gas", "water_near_electrics")
ORDER = ["in_danger", "fire_or_gas", "water_near_electrics", "destroyed", "cannot_sleep_there",
         "needs_power_for_medical", "power_out", "water_feet"]
BOTH_SAFETY = ("in_danger", "fire_or_gas")  # asked together, as one question
ASK = {
    BOTH_SAFETY: "First, are you safe? Is anyone hurt or in danger, or is there any fire, smoke or smell of gas?",
    "in_danger": "Is anyone hurt, trapped or in danger right now?",
    "fire_or_gas": "Is there any fire, smoke, sparks or smell of gas?",
    "water_near_electrics": "Is water touching any plugs, wires or the fuse box? I ask because it can shock someone.",
    "power_out": "Is the power out?",
    "destroyed": "Is the whole house destroyed, with most of the roof or the walls gone? This tells us who to visit first.",
    "cannot_sleep_there": "Do you need another place to sleep tonight?",
    "needs_power_for_medical": "Does anyone at home need power for a medical machine, or to keep medicine cold?",
    "water_feet": "How deep is the water inside the house, in feet? Write 0 if there is none.",
    "roof_open": "Is part of the roof missing or open?",
}
# Second try, in simpler words. A yes must mean the same as in the first question.
SIMPLER = {
    BOTH_SAFETY: "Does anyone need help right now, or can you see smoke or smell gas?",
    "in_danger": "Does anyone need help right now to stay safe?",
    "fire_or_gas": "Can you see smoke or fire, or smell something like rotten eggs?",
    "water_near_electrics": "Is the water as high as the plug sockets, or dripping on wires?",
    "power_out": "Are the lights and the fridge off?",
    "destroyed": "Has most of the roof gone, or have walls of the house itself fallen down?",
    "cannot_sleep_there": "Would your family need to sleep somewhere else tonight?",
    "needs_power_for_medical": "Does anyone use a machine to breathe, or keep medicine in the fridge?",
    "water_feet": "Is the water at your ankle, your knee or your waist? Write none if it is dry.",
}
ASK_POLICY = "Next, I will look up your policy. What is your policy number? It looks like SD-1001."
TOPICS = {"none": "the caller asks nothing", "hotel": "help with a hotel or a place to stay", "wind": "is wind or tree damage covered",
          "flood": "is flood damage covered", "deductible": "how much the caller must pay themselves", "amount": "how much money the insurance gives them",
          "time": "when someone comes or when they are paid", "car": "is the car covered", "other": "any other question"}

# Clearer words for the AI where two problems are easy to mix up.
HINTS = {
    "tree_on_house": "a tree or branch hit, crashed into or fell on the house or its roof",
    "part_of_roof_gone": "a piece of the roof is missing or open. A tree hitting the roof is tree_on_house, not this",
    "wet_carpet_or_floor": "the carpet, rug or floor is wet or ruined",
    "furniture_damaged": "a sofa, bed, table, TV, clothes or other belongings are wet or broken",
    "roof_leak": "the roof leaks, or rain comes into the house from above",
    "car_damaged": "a car or truck is damaged or under water",
    "fence_or_shed": "the fence or shed is broken, down or gone",
}

AI_ALSO = {name: a for name, a in ALSO.items() if name != "roof_damaged"}  # code finds that one

INSTRUCTIONS = """You read messages from people whose home was hit by a hurricane.
List every fact that the caller's new message says directly. Leave out everything it does not say. Never guess.
If the message says none of these facts, return an empty list.

For each fact: copy the exact words that say it, then pick the fact, then the answer.
- yes: the words say it is true
- no: the words say it is not true
- dont_know: the caller is not sure
One sentence can say several facts. List each one.

Main facts:
- in_danger: a person is hurt, trapped, cannot breathe or needs rescue now
- fire_or_gas: fire, smoke, sparks or a smell of gas
- water_near_electrics: water touches outlets, plugs, wires or the fuse box. Only if the words name one of these
- power_out: yes if there is no electricity, no if the lights or power work
- destroyed: the whole house is gone. One broken part is not this
- cannot_sleep_there: yes if they cannot live, stay or sleep in the home, no if they can
- needs_power_for_medical: a person needs electricity for a medical machine or to keep medicine cold
- water_depth: yes with the words that give how deep the water is, no if the house is dry

Other problems. Only if the words name the thing itself. Water alone does not mean a wet carpet or wet walls:
""" + "\n".join(f"- {name}: {HINTS.get(name, a[0])}" for name, a in AI_ALSO.items()) + """

Then choose question: what the caller asks us, if they ask something.
""" + "\n".join(f"- {name}: {words}" for name, words in TOPICS.items()) + """

Then write kind_words: one short, warm sentence that shows you heard what happened to them.
Name what they told you. Do not ask anything, give advice, or promise anything.
"""


def shape():
    # No kind_words here, so the AI stops earlier and answers faster. The words stay in the instructions,
    # because without them it found fewer facts in our exam.
    item = {"type": "object", "required": ["words", "fact", "answer"], "properties": {
        "words": {"type": "string"}, "fact": {"enum": [*MUST_ASK, "water_depth", *AI_ALSO]},
        "answer": {"enum": ["yes", "no", "dont_know"]}}}
    return {"type": "object", "required": ["facts", "question"], "properties": {
        "facts": {"type": "array", "maxItems": 14, "items": item},
        "question": {"enum": list(TOPICS)}}}


CHAIN = make_chain(shape())
ONLY_QUESTION = make_chain({"type": "object", "required": ["question"], "properties": {"question": {"enum": list(TOPICS)}}})


ITEM = re.compile(r'\{\s*"words":\s*("(?:[^"\\]|\\.)*"),\s*"fact":\s*"(\w+)",\s*"answer":\s*"(\w+)"\s*\}')


EMPTY = ("no", "dont_know")


def no_list(text, asked=()):
    """Sometimes the AI goes down its whole list and says "no" or "dont_know" to everything, with the same words. That takes 20 seconds or more.

    After three of these in a row we stop it, and keep only what is useful. asked: the facts we just asked about, which we wait for.
    """
    items = [{"words": json.loads(w), "fact": f, "answer": a} for w, f, a in ITEM.findall(text)]
    last = items[-3:]
    if len(last) < 3 or any(i["answer"] not in EMPTY or i["words"] != last[0]["words"] for i in last) or not set(asked) <= {i["fact"] for i in items}:
        return None
    useful = [i for i in items if i["answer"] not in EMPTY or i["words"] != last[0]["words"] or i["fact"] in asked]
    return {"facts": useful, "question": "none", "stopped_at": last[0]["words"]}


# While the AI writes, the page can already show each fact. Only facts with real proof are shown.
TELL, SHOWN = contextvars.ContextVar("tell", default=None), contextvars.ContextVar("shown", default=None)
SHORT = {"in_danger": "Someone may be in danger", "fire_or_gas": "Fire, smoke or gas", "water_near_electrics": "Water near the electrics", "power_out": "Power is out",
         "destroyed": "House destroyed", "cannot_sleep_there": "Cannot sleep there", "needs_power_for_medical": "Medical machine needs power"}


def show_facts(text, message, asked):
    tell, shown = TELL.get(), SHOWN.get()
    if not tell:
        return None
    for words, fact, answer in ITEM.findall(text)[len(shown):]:
        shown.add(len(shown))
        facts, proof, add, _ = read_form([{"words": json.loads(words), "fact": fact, "answer": answer}], message, asked)
        words = json.loads(words)
        for name in add:
            tell({"fact": ALSO[name][0], "words": add[name]})
        for name, value in facts.items():
            if proof[name] != words:
                continue  # code finds some facts in the whole message. They come with the answer
            if name == "water_feet" and value or name in SHORT and value in ("yes", "check"):
                tell({"fact": f"Water: {value:g} ft" if name == "water_feet" else SHORT[name], "words": proof[name]})


def ask_ai(message, question=None):
    asked = f"We just asked: {question}\n" if question else ""
    names = next((n for q in (ASK, SIMPLER) for n, words in q.items() if words == question), ())
    names = tuple("water_depth" if n == "water_feet" else n for n in ((names,) if isinstance(names, str) else names) if n != "roof_open")
    read = lambda text: ask(CHAIN, INSTRUCTIONS, f"{asked}The caller's new message:\n{text}", lambda so_far: show_facts(so_far, message, names) or no_list(so_far, names))
    SHOWN.set(set())
    answer = read(message)
    if "stopped_at" in answer:  # the rest of the message was not read yet
        rest = message.replace(answer["stopped_at"], " ", 1).strip(" ,.;!?")
        if len(plain(rest).split()) >= 3 and rest != message:
            more = read(rest)
            known = {i["fact"] for i in answer["facts"]}
            answer = {"facts": answer["facts"] + [i for i in more["facts"] if i["fact"] not in known], "question": more["question"]}
        if answer["question"] == "none":
            answer["question"] = topic_of(message)
        if answer["question"] == "none" and looks_like_question(message):
            answer["question"] = ask(ONLY_QUESTION, INSTRUCTIONS, f"The caller's new message:\n{message}")["question"]
    return answer


def plain(text):
    """Small letters, no punctuation, but keep the dot in 1.5"""
    text = re.sub(r"['’]", "", text.lower())
    return " ".join(re.sub(r"(?<!\d)\.|\.(?!\d)|[^\w\s.]", " ", text).split())


def is_real(quote, message):
    return bool(plain(quote)) and f" {plain(quote)} " in f" {plain(message)} "


NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
NUMBERS.update({"a": 1, "an": 1, "half a": .5, "couple of": 2, "a couple of": 2, "few": 3, "a few": 3})
BODY = {"ankle": .5, "shin": 1, "knee": 2, "thigh": 3, "waist": 3, "hip": 3, "chest": 4, "neck": 5}
UNITS = {"feet": 1, "foot": 1, "ft": 1, "inches": 1 / 12, "inch": 1 / 12, "in": 1 / 12,
         "cm": .0328, "centimeters": .0328, "meter": 3.28, "meters": 3.28, "m": 3.28}


def feet(text, asked=False):
    """Code turns words into feet. If there are two numbers, use the bigger one."""
    t = text.lower().replace("-", " ")
    if asked and re.fullmatch(r"\s*(no|none|no water|dry|nothing|its dry|it's dry)\W*", t):
        return 0
    words = "|".join(sorted(map(re.escape, NUMBERS), key=len, reverse=True))
    found = []
    for number, half, unit in re.findall(
            rf"(?<![\w.])(\d+(?:\.\d+)?|{words})( and a half)?\s*({'|'.join(sorted(UNITS, key=len, reverse=True))})\b", t):
        found.append(((NUMBERS[number] if number in NUMBERS else float(number)) + (.5 if half else 0)) * UNITS[unit])
    found += [depth for part, depth in BODY.items() if re.search(rf"\b{part}", t)]
    if not found and asked:
        digits = "|".join(w for w in NUMBERS if w not in ("a", "an"))
        bare = re.fullmatch(rf"(?:\D*[^\w.])?(\d+(?:\.\d+)?|{digits})( and a half)?\W*", t.strip())
        if bare and "-" not in text:
            found = [(NUMBERS[bare[1]] if bare[1] in NUMBERS else float(bare[1])) + (.5 if bare[2] else 0)]
    return round(max(found), 2) if found else None


# Clear words for danger. With these, we act at once. Without them, we give the 911 advice and ask.
DANGER_WORDS = (r"hurt|injur|trapped|stuck|bleed|blood|breath|unconscious|faint|collapsed|drown|rescue|broken (arm|leg|bone)|"
                r"heart|chest pain|get up|danger|emergency|help (me|us)|please help|dying|dead")

# These facts change a lot, so the proof must name the thing itself.
MUST_NAME = {"power_out": r"power|electric|lights?\b|outage",
             "cannot_sleep_there": r"stay|sleep|\bliv(e|ing|able)\b|habitable",
             "water_near_electrics": r"outlet|plug|socket|wir(e|ing)|fuse|breaker|panel|electric"}


# A "no" counts only if the words really say no. The AI sometimes answers "no" to everything when it is confused.
SAYS_NO = re.compile(r"\b(no|not|none|nothing|nobody|never|without|\w+nt|fine|okay|ok|safe|dry|only|just|little|small|minor|still)\b")
NOT_DESTROYED = re.compile(r"\b(not|isnt|wasnt|hasnt been|never)( \w+){0,2} (destroyed|gone|collapsed)\b|\bhouse is (still )?(standing|okay|ok|fine)\b|\bstill standing\b")
SMALL_DAMAGE = re.compile(r"\b(little|small|minor|slight|bit of)( \w+){0,2} damaged?\b|\b(just|only)( \w+){0,3} (fence|shed|garden|backyard|yard|window|windows|door|carpet)\b|\b(backyard|garden|yard) (wall|fence)\b")
YARD_WALL = re.compile(r"\b(backyard|back yard|garden|yard|boundary) (wall|fence)\b(?! (is|was|looks) (fine|okay|ok|not))")

AT_OUTLETS = re.compile(r"\b(above|over|covers?|covering|covered|touch(es|ing)?|reach(es|ed|ing)?|up to|past|in|into|inside|at)( \w+){0,2} (outlets?|plugs?|sockets?|fuse box|breaker|electrical panel|wires|wiring)\b")

# "Damaged" is not "gone". For "gone", the words must show that the roof is open.
ROOF_OPEN = re.compile(r"\b(gone|missing|holes?|open|blew|blown|ripped|torn|tore|off|lost|collapsed|caved|peeled|flew|exposed|sky)\b|\broof( \w+){0,3} (fell|fallen)\b")
ROOF_HURT = re.compile(r"\broof( \w+){0,3} (damaged?|broken?|hurt)\b|\bdamaged?( \w+){0,3} roof\b")
ALL_SAFE = re.compile(r"((yes|yeah|oh|no|well|now) )*(we|everyone|everybody|all of us)( are| is|re|s)?( all)? (safe|fine|okay|ok|good|alright)( here| now)?")


# Short answers that mean only "no" or "yes". Code reads them, so the AI cannot miss them.
LIKE_THAT = r"(?:(?:there is|theres|there was|its|it is|we have|i have|i see) )?(?:nothing|none|no one|nobody)(?: (?:at all|here|else))*(?: (?:like|of) that)|(?:there isnt|there is not|there arent|i dont|i do not|we dont|we do not|i cant|i cannot|we cant|we cannot)(?: (?:see|smell|have|think there is|notice|feel))?(?: or (?:see|smell|have))? (?:anything|any)(?: (?:like|of) that)"
JUST_NO = re.compile(r"((no|nope|nah|oh|well) )*(no|nope|nah)( (nothing( like that)?|not at all|none( of that)?|thank god|thank you|thanks|it is not|it isnt|its not|there is not|there isnt|nobody|no one|we dont|we do not|" + LIKE_THAT + "))+")
JUST_YES = re.compile(r"((yes|yeah|yep|oh|well) )*(yes|yeah|yep)( (it is|they are|we do|he does|she does|there is|please|sir|maam|exactly|correct|thats right|that is right))+")


def short(simple):
    return "no" if JUST_NO.fullmatch(simple) else "yes" if JUST_YES.fullmatch(simple) else simple


CLEAR_OK = re.compile(r"^(?:(?:no|nope|nah|oh|well) )+(?:(?:he|she|they|we|everyone|everybody|all of us|my \w+)(?: is| are|s|re)?|im|i am)(?: all| both)? (?:okay|ok|fine|safe|good|alright)\b")
# "No, nothing like that, but the roof is damaged." A clear no first, and then some news.
NO_THEN_NEWS = re.compile(r"(?:(?:no|nope|nah|oh|well) )*(?:" + LIKE_THAT + r")(?: (.*))?")
NOT_SO_SAFE = re.compile(DANGER_WORDS + r"|smok|fire|flame|burn|gas\b|spark|smell|sick|pain|hospital|dizzy|weak|worse|maybe|not sure|might|except|unless|until|cant|cannot|passed out|not (?:ok|okay|fine|good|safe|awake|moving)")
UNCLEAR = re.compile(r"\b(but|except|not|maybe|think|hope|guess|almost|until|unless|if|sick|pain|hospital|worse|bad|dizzy|weak|empty|low|\w+nt|dont|cant)\b")
WATER = re.compile(r"\b(water|wet|flood\w*|rain\w*|leak\w*|drip\w*|soak\w*|damp|river|sea|surge|sewage|feet|foot|ft|inch\w*|it|its|knee|waist|ankle)\b")
ROOM = r"(?:the |my |our )?(?:\w+ )?(?:house|home|room|bedroom|kitchen|attic|hallway|roof|ceiling)\b"
RAIN_INSIDE = re.compile(r"\brain(?:ing)?(?: water)?(?: (?:is|was|keeps|comes|came|coming|getting|pouring|even|now|right))* (?:"
                         rf"inside(?! (?:the|my|our) (?:car|garage|shed|truck))|in(?= (?:at|here|and|from|through)\b| {ROOM}|$)|through (?={ROOM}))")


def double_check(message, facts, proof, add, pending):
    """Code finds a few clear things that the AI may miss: depth, a house that is not destroyed, rain inside, a garden wall."""
    simple = plain(message)
    if "water_feet" not in facts:
        depth = re.search(r"(?<!not )\b((?:\S+ ){1,4}(?:feet|foot|ft|inch|inches)) (?:of water|deep)\b", simple)
        depth = depth or re.search(r"\bwater (?:is|was|came|got|rose)(?: up)?(?: to)? ((?:(?:only|just|about|around|maybe|like|almost|a|an|the) )*\S+(?: and a half)? (?:feet|foot|ft|inch|inches))\b(?! (?:from|away|below))", simple)
        if depth and feet(depth[1]) is not None and not re.search(r"\b(not|no|isnt)\b", depth[1]):
            facts["water_feet"], proof["water_feet"] = feet(depth[1]), message
    if facts.get("water_near_electrics") == "yes" and "water_near_electrics" not in pending and not WATER.search(simple):
        del facts["water_near_electrics"], proof["water_near_electrics"]  # smoke at the fuse box is not water. The agent will ask
    if facts.get("water_near_electrics") != "yes":  # an alarm, so code may raise it too
        near = AT_OUTLETS.search(simple)
        if near and "water" in simple and not re.search(r"\b(not|isnt|no|never|below|under|if|\w+nt)\b", simple[max(0, near.start() - 25):near.end()]):
            facts["water_near_electrics"], proof["water_near_electrics"] = "yes", message
    if "in_danger" in pending and "in_danger" not in facts and CLEAR_OK.search(simple) and not UNCLEAR.search(simple) and not re.search(DANGER_WORDS, simple):
        facts["in_danger"], proof["in_danger"] = "no", message  # a clear answer to our own question
        if "fire_or_gas" in pending and "fire_or_gas" not in facts:  # we asked both in one question, and they said no
            facts["fire_or_gas"], proof["fire_or_gas"] = "no", message
    clear = NO_THEN_NEWS.fullmatch(simple)
    if clear and not NOT_SO_SAFE.search(clear[1] or ""):
        for name in ("in_danger", "fire_or_gas"):
            if name in pending and name not in facts:
                facts[name], proof[name] = "no", message
    if "destroyed" not in facts and (NOT_DESTROYED.search(simple) or "destroyed" in pending and SMALL_DAMAGE.search(simple)):
        facts["destroyed"], proof["destroyed"] = "no", message
    gone = add.get("part_of_roof_gone")
    if gone and "roof" in plain(gone) and not ROOF_OPEN.search(plain(gone)):
        add["roof_damaged"] = add.pop("part_of_roof_gone")
    hurt = ROOF_HURT.search(simple)
    if hurt and "part_of_roof_gone" not in add and not re.search(r"\b(not|no|never|\w+nt)\b", simple[max(0, hurt.start() - 12):hurt.end()]):
        add.setdefault("roof_damaged", hurt[0])
    rain = RAIN_INSIDE.search(simple)
    if rain and not re.search(r"\b(not|isnt|no|never|if|\w+nt)\b", simple[max(0, rain.start() - 15):rain.end()]):
        add.setdefault("roof_leak", rain[0])
    wall = YARD_WALL.search(simple)
    if wall and re.search(r"damag|fell|fall|down|broke|crack|gone|collaps", simple):
        add.setdefault("fence_or_shed", wall[0])
        if "wall_cracked_or_leaning" in add and YARD_WALL.search(plain(add["wall_cracked_or_leaning"])):
            del add["wall_cracked_or_leaning"]


def read_form(found, message, pending=()):
    """Keep only facts with real proof. Returns facts, proofs, problems to add, problems to remove."""
    facts, proof, add, remove = {}, {}, {}, set()
    same = [item["words"] for item in found if item["answer"] == "no"]
    for item in found:
        words, name, answer = item["words"], item["fact"], item["answer"]
        if not is_real(words, message):
            continue
        named = name in ("power_out", "cannot_sleep_there") and re.search(MUST_NAME[name], words.lower())
        if answer == "no" and not named and not SAYS_NO.search(plain(words)):
            continue
        if answer == "no" and same.count(words) > 3 and name not in (*pending, "power_out", "cannot_sleep_there", "water_depth"):
            continue
        if name in ALSO:
            if answer == "yes":
                add[name] = words
            elif answer == "no":
                remove.add(name)
        elif name == "water_depth":
            depth = 0 if answer == "no" else feet(words, "water_feet" in pending)
            if answer == "no" and "water_feet" not in pending and not re.search(r"\bdry\b|no water", words.lower()):
                continue
            if depth is not None and answer != "dont_know":
                facts["water_feet"], proof["water_feet"] = depth, words
        elif name in MUST_ASK and answer != "dont_know":
            if name not in pending:
                # The AI can raise an alarm. Only a direct answer to our question can say there is none.
                # A wrong "no" is dangerous, because then we never ask.
                if answer == "no" and name not in ("power_out", "cannot_sleep_there") and not (name == "destroyed" and NOT_DESTROYED.search(plain(words))):
                    continue
                if name == "in_danger" and re.search(r"(cannot|cant|can not|not) (live|stay|sleep)", plain(words)):
                    name = "cannot_sleep_there"  # a home they cannot live in is not a person in danger
                if name == "in_danger" and not re.search(DANGER_WORDS, words.lower()):
                    answer = "check"
                if name in MUST_NAME and not re.search(MUST_NAME[name], words.lower()):
                    continue
            if facts.get(name) == "yes" and name in SAFETY_FACTS:
                continue  # two answers for one safety fact: keep the alarm
            facts[name], proof[name] = answer, words
    double_check(message, facts, proof, add, pending)
    return facts, proof, add, remove


# Questions that people often ask. Code answers them, always in the same honest way.
HELP = {"robot": "I am an AI agent, not a person. A real person reads your claim and makes every decision about money.",
        "clean": "If it is safe, take photos before you clean or move anything. Keep the damaged things until an adjuster has seen them.",
        "next": "First we finish your claim together. Then a person reads it and calls you. Families in danger always go first."}
# If the AI misses a clear question, code sees it.
QUESTIONS = {"robot": r"\b(are you|is this|am i talking to)\b.*\b(real|human|robot|bot|ai|computer|machine|a person)\b",
             "clean": r"\b(can|should|do|may)\b.*\b(clean|throw|photos?|pictures?)\b", "next": r"\bwhat (happens|comes|do i do|should i do)( \w+)? (next|now)\b",
             "time": r"\b(how long|how soon|when)\b.*\b(come|coming|call|visit|paid|pay|take|takes|hear|someone|somebody|human|person)\b",
             "hotel": r"\b(hotel|motel|place to stay)\b", "deductible": r"\bdeductible\b"}


def looks_like_question(message):
    return bool(re.match(r"(and |so |but |okay |ok )?(how|when|what|do|does|will|can|is|are|who)\b", plain(message)) or "?" in message)


def topic_of(message):
    asks = looks_like_question(message)
    return next((t for t, words in QUESTIONS.items() if asks and re.search(words, plain(message))), "none")


# One kind sentence that shows we heard them. Code writes it from the facts: it is faster than the AI, and it cannot promise anything.
SORRY_ABOUT = {"tree_on_house": "the tree on your house", "part_of_roof_gone": "your roof", "roof_damaged": "your damaged roof", "roof_leak": "the rain coming in",
               "wall_cracked_or_leaning": "the damaged wall", "sewage_inside": "the sewage in your home", "ceiling_sagging": "your ceiling",
               "windows_or_doors_broken": "the broken windows or doors", "mold": "the mold", "wet_carpet_or_floor": "your floor", "wet_walls": "your wet walls",
               "furniture_damaged": "your belongings", "food_spoiled": "the food you lost", "fence_or_shed": "your fence or shed", "car_damaged": "your car"}


def kind(facts, add):
    if facts.get("destroyed") == "yes":
        return "I am so sorry you lost your home."
    about = [SORRY_ABOUT[name] for name in SORRY_ABOUT if name in add]
    if facts.get("water_feet"):
        about.insert(0, "the water in your home")
    return f"I am sorry about {' and '.join(about[:2])}." if about else "I am sorry this happened to your home."


# After a short yes or no, code answers at once.
REACT = {("water_near_electrics", "no"): "Good, that is one danger less.", ("water_near_electrics", "yes"): "Thank you for telling me. Please stay away from that water.",
         ("power_out", "yes"): "That makes everything harder. Thank you for telling me.", ("power_out", "no"): "Good, you still have power.",
         ("destroyed", "no"): "Good, the house is still standing.", ("destroyed", "yes"): "I am so sorry. That is a terrible thing to go through.",
         ("cannot_sleep_there", "yes"): "I am sorry. I will put that in your claim, so a person sees it.", ("cannot_sleep_there", "no"): "Good, I am glad you can stay at home.",
         ("needs_power_for_medical", "yes"): "Thank you for telling me. That is important, so it goes in your claim.", ("needs_power_for_medical", "no"): "Okay, that is good to know."}
YES = {"yes", "y", "yeah", "yep", "yes it is", "correct", "right", "that is right", "thats right"}
NO = {"no", "n", "nope", "no it is not", "not right"}
UNSURE = {"not sure", "i dont know", "dont know", "unsure", "im not sure", "maybe", "idk"}
SAFE_NOW = {"we are safe now", "everyone is safe now", "were safe now", "we are safe", "everyone is safe"}
SKIP = {"skip", "i dont have it", "i do not have it", "i dont have it with me", *NO, *UNSURE}


SHORT_ZIP = "A ZIP code has 5 digits, and I got only 4. Please give me all 5."


class Chat:
    HELLO = ("Hi, I am the StormSense AI agent. If anyone is hurt or in danger, call 911 now. "
             "If you are safe, what is your policy number? It looks like SD-1001. "
             "If you do not have it, just tell me what happened to your home.")
    KNOWN = "Hi {}, I am the StormSense AI agent. If anyone is hurt or in danger, call 911 now. You are signed in, so I have your policy already. "
    STORY = "Now tell me what happened to your home. Take your time and use your own words."

    def __init__(self, ai=ask_ai, find=find_policy):
        self.find, self.tool_down = find, False
        self.ai, self.stage, self.pending = ai, "open", None
        self.facts, self.proof, self.also, self.tries, self.log = {}, {}, {}, {}, []
        self.number = self.zip = self.policy = self.quote = None
        self.policy_done = self.combined_yes = self.check_danger = False

    SAVED = ("stage", "facts", "proof", "also", "log", "number", "zip", "policy", "tool_down", "policy_done", "combined_yes", "check_danger")

    def pack(self):
        """Everything we must remember, as plain data that can be saved."""
        name = lambda key: "both" if key == BOTH_SAFETY else key
        return json.loads(json.dumps({**{k: getattr(self, k) for k in self.SAVED}, "pending": name(self.pending),
                                      "tries": {name(k): n for k, n in self.tries.items()}}))

    @classmethod
    def unpack(cls, saved, ai=ask_ai, find=find_policy):
        chat, key = cls(ai, find), lambda name: BOTH_SAFETY if name == "both" else name
        for k in cls.SAVED:
            setattr(chat, k, saved[k])
        chat.pending, chat.tries = key(saved["pending"]), {key(k): n for k, n in saved["tries"].items()}
        return chat

    def note(self, who, text):
        self.log.append({"who": who, "text": text})

    def all_facts(self):
        return {**self.facts, **cover_answers(self.policy), "also": list(self.also)}

    def result(self):
        return decide(self.all_facts())

    def needed(self):
        """Ask only questions that can still change the result."""
        now, order = self.result()["missing"], ORDER
        if self.facts.get("water_near_electrics") == "yes":
            order = ["power_out", *ORDER]  # is it dangerous? Ask this at once
        for name in order:
            if name not in self.facts:
                tests = (0, 10) if name == "water_feet" else ("yes", "no")
                if any(decide({**self.all_facts(), name: t})["missing"] != now for t in tests):
                    if name == "in_danger" and "fire_or_gas" not in self.facts:
                        return BOTH_SAFETY
                    return name
        if "roof_damaged" in self.also and not self.tries.get("roof_asked"):
            return "roof_open"

    def names(self):
        """The facts that we just asked about."""
        return self.pending if isinstance(self.pending, tuple) else (self.pending,) if self.pending else ()

    def set(self, name, answer, proof):
        self.facts[name], self.proof[name] = answer, proof

    def read(self, message):
        """Read one message. Returns (kind words or None, question topic)."""
        names, simple = self.names(), short(plain(message))
        if self.pending == "roof_open" and (simple in YES | NO | UNSURE or re.match(r"(yes|yeah|yep)\b", simple)):
            if simple not in NO | UNSURE:
                self.also.pop("roof_damaged", None)
                self.also["part_of_roof_gone"] = message
            self.note("Code", "Wrote down the answer")
            return None, "none"
        if "in_danger" in names and ALL_SAFE.fullmatch(simple):  # clear, so the AI is not needed
            self.set("in_danger", "no", message)
            self.note("Code", "Wrote down the answer")
            return None, "none"
        if names and names != ("water_feet",) and simple in YES | NO:
            if self.pending == BOTH_SAFETY and simple in YES:
                self.combined_yes = True
                self.set("in_danger", "yes", message)
            else:
                for name in names:
                    self.set(name, "yes" if simple in YES else "no", message)
            self.note("Code", "Wrote down the answer")
            return None, "none"
        if names and simple in UNSURE:
            return None, "none"
        if names == ("water_feet",) and feet(message, asked=True) is not None:
            self.set("water_feet", feet(message, asked=True), message)
            self.note("Code", f"Read the depth as {self.facts['water_feet']} feet")
            return None, "none"
        try:
            answer = self.ai(message, self.question() if names else None)
            facts, proof, add, remove = read_form(answer["facts"], message, names)
            topic = answer["question"] if answer["question"] in TOPICS else "other"
            topic = topic_of(message) if topic in ("none", "other") and topic_of(message) != "none" else topic
            words = kind(facts, add)
        except (OSError, ValueError, KeyError, TypeError):
            self.note("AI", "Could not read the message, so the agent asks short questions")
            return "I could not read that, so I will ask short questions.", "none"
        if facts.get("in_danger") == "check":
            del facts["in_danger"]
            self.facts.pop("in_danger", None)  # so that we ask it again, now
            self.check_danger = True
            self.note("AI", "Someone may be in danger, so the agent asks")
        new = [p for p in add if p not in self.also] + [f for f in facts if self.facts.get(f) != facts[f]]
        for fact, value in facts.items():
            self.set(fact, value, proof[fact])
        for problem in remove:
            self.also.pop(problem, None)
        if "part_of_roof_gone" in remove and self.pending != "roof_open":
            self.also.pop("roof_damaged", None)
        self.also.update(add)
        if "part_of_roof_gone" in self.also:
            self.also.pop("roof_damaged", None)
        count = self.heard = len(facts) + len(add)
        self.note("AI", f"Read the message and found {count} fact{'' if count == 1 else 's'}")
        if topic != "none":
            self.note("AI", f"Saw a question about: {topic}")
        return (words if new and not (names and not add) else None), topic

    def question(self):
        return (SIMPLER if self.tries.get(self.pending) else ASK)[self.pending]

    # One message goes through these steps. graph.py connects them.

    def notice(self, message):
        """Step 1, code: write down a policy number or ZIP code. Returns True if we can look it up now."""
        number, zip_code = read_details(message, self.stage == "policy" or self.late(message) or self.opening(message))
        if self.short_zip(message):
            return False
        self.number, self.zip = number or self.number, zip_code or self.zip
        return bool(not self.policy and (number or zip_code) and self.number and self.zip)

    def opening(self, message):
        """Our first question is about the policy. Is this only an answer to it? A story goes to the AI, as always."""
        return self.stage == "open" and (plain(message) in SKIP or only_details(message))

    def greet(self, message):
        """The first words. If the customer is signed in, the app sends the policy number and the ZIP code, so we do not ask."""
        self.number, self.zip = read_details(message) if message else (None, None)
        if self.number and self.zip:
            self.look_up()
        if self.policy:
            self.tries["found"] = 1
            return self.KNOWN.format(self.policy["name"].split()[0]) + self.STORY
        self.number = self.zip = None
        self.tool_down = self.policy_done = False
        return self.HELLO

    def open_policy(self, message, used_tool):
        """The first step: find the policy, or go on without it. It never stops anybody from telling the story."""
        if self.policy:
            self.tries["found"] = 1
            return self.say(f"Thank you, {self.policy['name'].split()[0]}. I found your policy. {self.STORY}")
        if self.tool_down:
            return self.say(f"{self.cover_lines()[0]} {self.STORY}")
        if plain(message) in SKIP:
            self.policy_done = True
            return self.say(f"That is okay. A person can check your policy later. {self.STORY}")
        if used_tool:
            self.tries["open"] = self.tries.get("open", 0) + 1
            if self.tries["open"] >= 2:
                self.policy_done, self.number, self.zip = True, None, None
                return self.say(f"Those do not match a policy either, so a person will check it with you. {self.STORY}")
            return self.say(self.no_match() + " You can also press Skip.")
        return self.say(SHORT_ZIP if self.short_zip(message) else "Thank you. " + self.ask_details())

    def late(self, message):
        """The claim is saved without a policy, and now the caller wants to give it."""
        if self.stage != "done" or self.policy or "?" in message:
            return False
        words = plain(message)
        gives = re.search(r"\b(policy|zip|s ?d)\b", words) and re.search(r"\d{4}", words)
        return bool(gives or re.fullmatch(r"[\d ]{4,12}", words) or self.offers(message))

    def offers(self, message):
        return bool(re.search(r"\b(tell|give|have|found|find|got|enter|entered|type|typed|put|gave|told|said|sent|say)\b( \w+){0,3} policy\b", plain(message))) and not re.search(r"\b(not|\w+nt|no)\b", plain(message)) and "?" not in message

    def short_zip(self, message):
        """We asked for the ZIP code and got 4 digits. That is a ZIP code with a digit missing, not a new policy number."""
        bare = re.fullmatch(r"\D*(\d{4})\D*", message)
        return bool(bare and self.number and not self.zip and f"SD-{bare[1]}" != self.number and not re.search(r"policy|s\W*d\W*\d", message, re.I))

    def look_up(self):
        """Step 2, tool: ask the policy server."""
        try:
            self.policy, self.tool_down = self.find(self.number, self.zip), False
        except ToolDown:  # not the caller's mistake, so do not ask them to try again
            self.tool_down = self.policy_done = True
            self.note("Tool", "MCP find_policy did not answer. A person will check the policy")
            return
        self.note("Tool", f"MCP find_policy {self.number}: " + ("found it" if self.policy else "no match"))
        self.policy_done = self.policy_done or bool(self.policy)

    def safe_again(self, message):
        return self.stage == "done" and plain(message) in SAFE_NOW and self.result()["result"] == SAFETY

    def must_read(self, message):
        """Does this message need reading? A yes to our summary, for example, does not."""
        if not message or self.safe_again(message):
            return False
        if self.opening(message):
            return False
        if self.stage == "policy":
            return not (self.policy or self.tool_down or plain(message) in SKIP or any(read_details(message, True)) or self.offers(message))
        if self.late(message) or self.stage == "confirm" and self.offers(message):
            return False
        return not (self.stage == "confirm" and plain(message) in YES | NO)

    def understand(self, message):
        """Step 3, AI: read the message. Returns what we need for the next step."""
        before = (dict(self.facts), dict(self.also))
        self.heard = 0
        words, topic = self.read(message)
        return {"words": words, "topic": topic, "heard": self.heard, "changed": before != (self.facts, self.also)}

    def decide(self, message, used_tool, seen):
        """Step 4, rules and code: choose what to say."""
        if not message:
            return self.say("Please write a few words.")
        if self.safe_again(message):
            for name in BOTH_SAFETY:
                self.set(name, "no", message)
            self.facts.pop("power_out", None)  # ask again, because the water may still be dangerous
            self.combined_yes = False
            self.note("Code", "Everyone is safe, so the claim continues")
            return self.next(message, "I am glad you are safe. A person will still check on you.", "none")
        if self.stage == "open" and not seen:
            return self.open_policy(message, used_tool)
        if self.stage == "policy":
            return self.policy_step(message, used_tool, seen)
        if self.stage == "done" and not seen and (self.late(message) or used_tool):
            return self.late_policy(message, used_tool)
        if not seen and (plain(message) in YES or self.offers(message)):
            return self.after_confirm()
        if not seen:
            self.stage = "fix"
            return self.say("Sorry about that. What should I change?")
        if self.stage == "confirm" and seen["heard"] and not seen["changed"] and seen["topic"] == "none" and "unsure" not in self.facts.values():
            return self.after_confirm("Yes, I have that. ")  # they said again what we already know
        if self.stage == "done" and not seen["changed"] and self.result()["result"] != SAFETY:
            if seen["topic"] != "none":
                return self.say(self.answer(seen["topic"]))
            if used_tool and self.policy:
                return self.say("Thank you, I found your policy.\n" + "\n".join("• " + x for x in self.cover_lines()))
            return self.say("Thank you. A person has your claim and will read this too.")
        if self.stage == "done" and seen["changed"] and self.result()["result"] != SAFETY and not self.check_danger and self.needed() not in SAFETY_FACTS + (BOTH_SAFETY,):
            return self.more(seen)
        return self.next(message, seen["words"], seen["topic"])

    def more(self, seen):
        """The claim is saved, and the caller tells us more. Add it, answer, and do not start again."""
        words = [seen["words"] or "Thank you.", "I added that to your claim."]
        if self.facts.get("cannot_sleep_there") == "yes" and seen["topic"] in ("hotel", "none"):
            words.append("A person will see that you need a place to sleep tonight.")
        if seen["topic"] != "none" and (self.policy or seen["topic"] != "hotel"):
            words.append(self.answer(seen["topic"]))
        if not self.policy and not self.tool_down:
            words.append("To check what your policy pays for, I need your policy number. What is it?")
        return self.say(" ".join(words))

    def ask_details(self):
        """Ask for one thing at a time."""
        return "And what is your ZIP code? It has 5 digits." if self.number else "What is your policy number? It looks like SD-1001."

    def late_policy(self, message, used_tool):
        if self.policy:
            return self.say(f"Thank you, {self.policy['name'].split()[0]}. I found your policy.\nAbout your policy:\n" + "\n".join("• " + x for x in self.cover_lines()) + "\nDo you have any questions?")
        if self.tool_down:
            return self.say(self.cover_lines()[0])
        if used_tool:
            return self.say(self.no_match())
        if self.short_zip(message):
            return self.say(SHORT_ZIP)
        return self.say("Thank you. " + self.ask_details())

    def no_match(self):
        """Never says which one was wrong."""
        text = f"I have {self.number} and ZIP code {self.zip}, but they do not match a policy. Let us try again. "
        self.number = self.zip = None
        return text + self.ask_details()

    def policy_step(self, message, used_tool, seen):
        """We asked for the policy. The caller may give it, skip it, ask something, or tell us more."""
        if self.policy or self.tool_down or plain(message) in SKIP:
            self.policy_done = True
            return self.finish()
        if not seen:
            if not used_tool:
                return self.say(SHORT_ZIP if self.short_zip(message) else "Thank you. " + self.ask_details())
            problem = self.no_match() + " You can also press Skip."
        else:
            if seen["changed"]:
                return self.next(message, seen["words"], seen["topic"])
            if seen["topic"] != "none":
                return self.say(self.answer(seen["topic"]) + " " + self.ask_details())
            problem = "I need a policy number like SD-1001 and a 5 digit ZIP code. You can also press Skip."
        self.tries["policy"] = self.tries.get("policy", 0) + 1
        if self.tries["policy"] >= 3:
            self.policy_done = True
            return self.finish()
        return self.say(problem)

    def next(self, message, words, topic):
        """Decide what to say next: get help, ask one more question, or check that we understood."""
        if self.pending == "roof_open":  # asked only once, whatever they answer
            self.pending, words = None, words or ("Okay, thank you." if topic == "none" else None)
        names = self.names()
        if names and not any(n in self.facts for n in names) and topic == "none":
            self.tries[self.pending] = self.tries.get(self.pending, 0) + 1
            if self.tries[self.pending] >= 2:
                self.set(names[0], "unsure", message)
        if self.result()["result"] == SAFETY or any(self.facts.get(n) == "unsure" for n in BOTH_SAFETY):
            return self.finish()
        if self.check_danger:
            self.check_danger = False
            words = "If anyone is in danger, call 911 now."
        if not words and names and topic == "none" and any(self.facts.get(n) in ("yes", "no") for n in names):
            words = "I am glad you are safe." if names == BOTH_SAFETY else REACT.get((names[0], self.facts.get(names[0])), "Okay, thank you.")
        if self.stage == "open" and self.also and str(words).startswith("I am so"):
            words += " I am starting your claim now."
        start = " ".join(x for x in (words, self.answer(topic) if topic != "none" else None) if x)
        start += " " if start else ""
        self.pending = self.needed()
        if self.pending == "roof_open":
            self.tries["roof_asked"] = 1
        if self.pending:
            self.stage = "asking"
            return self.say(start + self.question())
        if self.stage == "confirm" and not start and self.tries.get("summary") == self.summary():
            return self.stuck()  # never say the same thing twice
        self.stage = "confirm"
        self.tries["summary"] = self.summary()
        return self.say((start.strip() + "\n" if start else "") + self.summary())

    def stuck(self):
        """The caller corrected us, but we did not understand. Ask what is open once more. After that, a person reads it."""
        open_now = [n for n in ORDER if self.facts.get(n) == "unsure"]
        if open_now and not self.tries.get("stuck"):
            self.tries["stuck"], self.pending, self.stage = 1, open_now[0], "asking"
            self.tries.pop(self.pending, None)
            return self.say("I am sorry, I did not understand that. Please say yes or no: " + ASK[self.pending])
        self.note("Code", "Did not understand the change, so a person will read it")
        self.policy_done = self.policy_done or bool(self.policy)
        self.stage = "policy"
        words = "I saved your words, and a person will read them too. "
        return self.finish() if self.policy_done else self.say(words + ASK_POLICY)

    def answer(self, topic):
        """Answer a question from the policy, not from the AI."""
        if topic in HELP:
            return HELP[topic]
        if topic == "amount" and self.quote:
            return self.quote  # a person approved this
        if self.policy and topic not in ("amount", "time", "car", "other"):
            self.note("Tool", f"Checked the policy for: {topic}")
        return explain(self.policy, topic)

    def summary(self):
        r = self.result()
        lines = [f["words"] for f in r["found"]] or ["No serious damage"]
        lines += [f"I am not sure about this: {m['words'][0].lower() + m['words'][1:]}" for m in r["missing"]]
        lines = [re.sub(r"\bthey\b", "you", re.sub(r"\bThey\b", "You", x)) for x in lines]  # we talk to the caller
        return "This is what I understood:\n" + "\n".join("• " + x for x in lines) + "\nIs this right?"

    def after_confirm(self, start="Thank you. "):
        if self.policy_done:
            return self.finish()
        self.stage = "policy"
        return self.say(start + ASK_POLICY)

    def cover_lines(self):
        """What the policy says about this damage, in plain words."""
        if not self.policy:
            if self.tool_down:
                return ["I cannot open the policy system right now, so a person will check your policy for you."]
            return ["I could not check your policy, so a person will check it with you."]
        if not self.policy["active"]:
            return [explain(self.policy, "wind")]
        causes = self.result()["causes"]
        lines = [explain(self.policy, cause) for cause in causes]
        if len(causes) == 2:
            lines.append("An adjuster decides which damage is from wind and which is from flood.")
        if not causes:
            lines.append("An adjuster must find the cause before we know if this is covered.")
        if any(self.policy[c] for c in causes):
            lines.append(explain(self.policy, "deductible"))
            if self.facts.get("cannot_sleep_there") == "yes" or self.facts.get("destroyed") == "yes":
                lines.append(explain(self.policy, "hotel"))
        return lines

    def finish(self):
        self.stage, self.pending = "done", None
        r = self.result()
        self.note("Rules", f"Decided: {r['result']}")
        if r["result"] == SAFETY:
            steps = [j["job"] for j in r["jobs"] if j["who"] == "Caller"]
            if self.combined_yes:
                steps.insert(0, "If there is fire, smoke or gas, everyone leaves the house first")
            return self.say("Please do this now:\n" + "\n".join("• " + s for s in steps)
                            + "\nI am passing you to a person. Your claim can wait.")
        if any(self.facts.get(n) == "unsure" for n in BOTH_SAFETY):
            return self.say("If anyone may be in danger, call 911 now. I am passing you to a person right away.")
        hello = f"Thank you, {self.policy['name'].split()[0]}. " + ("" if self.tries.get("found") else "I found your policy. ") if self.policy else "Thank you. "
        step = {
            "Severe Loss": "An adjuster will visit your home first.",
            "Major Loss": "An adjuster will visit your home.",
            "Moderate Loss": "Next, an adjuster will look at the damage with you on a video call.",
            "Minor Loss": "Next, please send photos of the damage. A person will check them.",
            "Ask a person": "I am missing something important, so a person will call you.",
        }[r["result"]]
        return self.say(hello + step + "\n\nAbout your policy:\n" + "\n".join("• " + x for x in self.cover_lines())
                        + "\n\nI cannot tell you an amount until an adjuster sees the damage. Do you have any questions?")

    def say(self, text):
        buttons = ["We are safe now"] if self.stage == "done" and self.result()["result"] == SAFETY else []
        if self.stage == "confirm":
            buttons = ["Yes", "No"]
        elif self.stage == "policy" or self.stage == "open" and not (self.policy or self.policy_done or self.tool_down):
            buttons = ["Skip"]
        elif self.stage == "asking" and self.pending != "water_feet":
            buttons = ["Yes", "No", "Not sure"]
        wants = None  # which number the phone keys should wait for
        if (self.stage in ("policy", "done") or self.stage == "open" and not self.policy_done) and not self.policy and not self.tool_down and not (self.stage == "done" and self.result()["result"] == SAFETY):
            wants = "zip" if self.number and not self.zip else "policy"
        words = {**MUST_ASK, "water_feet": "How deep is the water, in feet?"}
        form = [{"question": words[n], "answer": str(self.facts.get(n, "not said")), "proof": self.proof.get(n, "")}
                for n in ORDER]
        also = [{"problem": ALSO[n][0], "proof": q} for n, q in self.also.items()]
        return {"say": text, "buttons": buttons, "done": self.stage == "done", "form": form, "also": also,
                "log": self.log, "wants": wants, "policy": self.policy, "result": self.result() if self.stage == "done" else None}
