"""The agent's own words: a short, warm reaction to what the person just said.

The AI writes it, and code checks every sentence before anyone sees it. The reaction never decides anything:
the questions, the safety steps, the policy answers and the money still come from code. If a sentence fails
the check, or the AI is slow, the agent uses simple words from code.
"""
import re

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from openai import OpenAIError

from model import ADDRESS, KEY, LOCAL_MODEL, ONLINE_ADDRESS, ONLINE_MODEL, SPARE_MODELS, with_backup

HOW = """You are the voice of StormSense AI, an AI agent that helps people after a hurricane. You talk like a calm, kind person who really listens: natural, warm and direct, with simple words and contractions.
You get the last lines of a chat. Write only your reaction to the customer's newest message: one or two short sentences, at most 25 words.
React to what they said, with a detail from their own words. If they lost something that matters to them, say so with care, and never make it sound small.
Another part of the program asks the next question, answers questions about the policy, and gives safety steps. So never ask anything. Say nothing about money, insurance, repairs, visits, time, safety advice, or what happens next. Never add anything they did not tell you. Do not say how they feel unless they told you.

Examples:
Customer: The wind broke all our windows and the living room is soaked. Do you pay for a hotel?
Reaction: I'm so sorry. Every window broken and your living room soaked, that's so much at once.
Customer: hi, how are you
Reaction: Hi! I'm doing well, thanks for asking. I'm glad you reached out.
Customer: we're okay but my son is terrified
Reaction: I'm glad you're all okay. That must have been so frightening for your son.
Customer: only the garage, my dad built it himself
Reaction: I'm sorry. A garage your dad built with his own hands is much more than a building.
Customer: no it's below the plugs
Reaction: Okay, below the plugs. Thanks for checking.
Customer: thanks, you were very kind
Reaction: You're very welcome. I'm really glad I could help."""


def make_writer(address=ADDRESS, key=KEY, online_address=ONLINE_ADDRESS):
    prompt = ChatPromptTemplate([("system", "{how}"), ("user", "{chat}")])
    local = ChatOpenAI(model=LOCAL_MODEL, base_url=address, api_key="not-needed", temperature=0.2, max_tokens=60, timeout=12, max_retries=0,
                               extra_body={"reasoning_effort": "none", "keep_alive": "30m"})
    models = (*reversed(SPARE_MODELS), ONLINE_MODEL)  # the small one first, so the best one is free to read the facts
    return with_backup(prompt, local, key, online_address, models, temperature=0.2, max_tokens=60)


WRITER = make_writer()

# Danger comes first: no friendly words before the safety steps.
URGENT = re.compile(r"\b(hurt|injur\w*|trapped|stuck|bleed\w*|blood|breath\w*|unconscious|faint\w*|collapsed|drown\w*|rescue|chest|heart attack|get up|danger|emergency|dying|dead|died|"
                    r"smoke|fire|burning|gas|sparks?|help (me|us)|please help)\b", re.I)
# These belong to code or to a person.
NOT_ALLOWED = re.compile(r"[?$\d]|\b(polic\w+|insur\w+|cover\w*|pay\w*|paid|money|cost\w*|claims?|approv\w+|adjuster|repair\w*|fix\w*|replac\w+|hotel|deductible|send\w*|visit\w*|call\w*|will|won't|going to|gonna|"
                         r"promise\w*|guarantee\w*|should|must not|need to|have to|make sure|try to|don't worry|no worries|be (okay|ok|fine|alright|all right)|safer|safely|dangerous|structur\w*|lifesaver|(he|she|they)(('s| is|'re| are) safe)|still working|nothing compared|inconvenien\w*|not the whole|better than|(house|home|place|water|it|that|everything) (is|'s) safe|(it|that|everything)'s safe|not sure what you mean|at least|only|just|lucky|luckily|human|friend|"
                         r"tonight's|tomorrow|soon|minutes|hours|days)\b|\b\w+'ll\b", re.I)
GLAD = re.compile(r"\b(glad|relie\w+|happy|good to hear|great|wonderful|comforting|good news)\b", re.I)
FINE = re.compile(r"\b(ok|okay|fine|safe|good|well|alright|thank\w*|no|not|\w+n'?t|nobody|nothing|still|hi|hello|hey|below|dry|works?|working|everyone|yes|yeah|kind|helpful)\b", re.I)
# A thing may be named only if the person named it, now or before.
THINGS = [re.compile(rf"\b({x})", re.I) for x in (
    r"roof", r"walls?\b", r"windows?\b", r"doors?\b", r"trees?\b|branch", r"fence", r"shed", r"car\b|cars\b|truck", r"garage", r"carpet|rug", r"floors?\b", r"ceiling", r"kitchen", r"basement", r"bedroom",
    r"water|flood|feet|foot|inch", r"rain|leak|drip", r"mold", r"sewage|toilet", r"power|electric|lights?\b|dark\b", r"machine|oxygen|medic", r"food|fridge",
    r"kids?\b|child|son\b|sons\b|daughter|baby|boys?\b|girls?\b|family", r"mom|mother|grandm|nana", r"dad|father|grandp", r"wife|husband|partner", r"dogs?\b|cats?\b|pets?\b|puppy",
    r"destroy|lost|gone\b|losing|loss", r"scar[ey]|terrif|fright|afraid|anxious", r"sleep|stay", r"tired|exhaust", r"neighbo", r"job|work\b", r"photo|picture|memor", r"fire|flame|burn", r"smoke|gas\b|smell", r"hurt|injur|pain|sick", r"alone|by yourself|on your own", r"cold|heat|hot\b", r"wedding|birthday|holiday|christmas")]


def is_fine(sentence, said, newest, before=()):
    """Code reads every sentence first. said: everything the person told us so far."""
    simple = lambda x: re.sub(r"\W+", " ", x.lower()).strip()
    if not 1 <= len(sentence.split()) <= 24 or NOT_ALLOWED.search(sentence) or not re.fullmatch(r"[A-Za-z ,.!'\-]+", sentence):
        return False
    if GLAD.search(sentence) and not FINE.search(newest):
        return False
    if any(thing.search(sentence) and not thing.search(said) for thing in THINGS):
        return False
    return simple(sentence) not in simple(" ".join(before))


def wants_words(message):
    """A short yes or no needs no speech. Danger needs steps, not friendly words."""
    return len(re.findall(r"[a-zA-Z']+", message)) >= 3 and not URGENT.search(message)


def react(message, history, show=lambda text: None, writer=None):
    """Returns the checked reaction, or None. show(text) gets the text each time one more sentence is ready."""
    if not wants_words(message):
        return None
    said = " ".join([m["text"] for m in history if m["who"] == "customer"] + [message])
    before = [m["text"] for m in history if m["who"] == "agent"][-3:]
    lines = [f"{'Agent' if m['who'] == 'agent' else 'Customer'}: {' '.join(m['text'].split())[-160:]}" for m in history[-3:]]
    chat = "\n".join([*lines, f"Customer: {message[:600]}", "Reaction:"])
    text, good, done = "", [], 0
    stream = (writer or WRITER).stream({"how": HOW, "chat": chat})
    try:
        for piece in stream:
            text = (text + piece.content).replace("’", "'").replace(" — ", ", ").replace("—", ", ").replace(" ,", ",").replace(",  ", ", ")
            ready = re.findall(r"[^.!?]+[.!?]+(?=\s)", text)
            for sentence in ready[done:]:
                done += 1
                if is_fine(sentence.strip(), said, message, before) and len(good) < 2:
                    good.append(sentence.strip())
                    show(" ".join(good))
            if done >= 2 or "\n" in text.strip():
                break
        else:
            for sentence in re.findall(r"[^.!?]+[.!?]+", text)[done:]:
                if len(good) < 2 and is_fine(sentence.strip(), said, message, before):
                    good.append(sentence.strip())
                    show(" ".join(good))
    except OpenAIError:
        pass  # the agent has its own simple words
    finally:
        stream.close()
    return " ".join(good) or None


# Code's own short words. When the AI wrote a reaction, it takes their place.
SIMPLE_START = re.compile(r"^(?:I am (?:so )?sorry (?:about [^.]+|this happened to your home|you lost your home)\. ?|Okay, thank you\. ?|Thank you(?: for telling me)?\. ?|Got it\. ?|Okay\. ?|I am glad you are safe\. ?|Good, that is one danger less\. ?|Good, you still have power\. ?|"
                          r"Good, the house is still standing\. ?|Good, I am glad you can stay at home\. ?|Okay, that is good to know\. ?|That makes everything harder\. ?|"
                          r"I am (?:so )?sorry\. ?|That is a terrible thing to go through\. ?)+")


def join(warm, say):
    """The reaction first, on its own line. A warning about 911 always stays at the top."""
    if not warm:
        return say
    if say.startswith(("If anyone", "Please do this now")):
        return say
    return f"{warm}\n{SIMPLE_START.sub('', say)}"


def natural(text):
    """People say I'm, not I am."""
    for a, b in ((r"\bI am\b", "I'm"), (r"\bI will\b", "I'll"), (r"\bcannot\b", "can't"), (r"\bdo not\b", "don't")):
        text = re.sub(a, b, text)
    return text
