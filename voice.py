"""The phone voice: it listens and it speaks. Both run on this Mac, so no sound leaves the computer.

Whisper turns sound into words. The Mac's own voice reads the answer. The agent in between is the same as in the chat.
"""
import io
import os
import re
import subprocess
import tempfile
import threading
import wave

from policy_tool import only_details

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # use the model on this computer, never download
VOICE = "Samantha"
LOCK, EARS = threading.Lock(), []


def ears():
    """Load the listening model once. It is about 145 MB."""
    with LOCK:
        if not EARS:
            from faster_whisper import WhisperModel
            EARS.append(WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True))
        return EARS[0]


def samples(sound):
    """Read a simple WAV file: one channel, 16 bits, 16,000 samples a second."""
    import numpy
    try:
        with wave.open(io.BytesIO(sound)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
                raise ValueError
            return numpy.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768
    except (wave.Error, EOFError, ValueError):
        raise ValueError("I could not read that sound")


def hear(sound):
    """Sound in, words out. sure is False if we should ask the caller to say it again."""
    wave_form = samples(sound)
    try:
        model = ears()
    except Exception:
        raise ValueError("The listening part did not start. Start the app with .venv/bin/python")
    parts = list(model.transcribe(wave_form, language="en", beam_size=5, vad_filter=True, condition_on_previous_text=False,
                                  initial_prompt="A call about storm damage to a home: policy number, ZIP code, roof, flood, feet of water.")[0])
    text = " ".join(p.text.strip() for p in parts).strip()
    sure = bool(re.search(r"\w", text)) and all(p.avg_logprob > -1.0 and p.no_speech_prob < .6 for p in parts)
    return {"text": text, "sure": sure}


DIGITS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())} | {"oh": "0", "o": "0"}
YES = r"(yes|yeah|yep|yup|correct|right|sure|exactly|it is|they are|we do|i do|there is|thats (right|correct)|that is (right|correct)|all (right|correct)|please)"
NO = r"(no|nope|nah|not at all|none|nobody|no one|no it isnt|it isnt|it is not|its not|there isnt|there is not|we dont|were (fine|ok|okay|good|all safe|all good|all fine|all okay|safe)|we are (fine|ok|okay|good|all safe|all good|all fine|all okay|safe)|every(one|body) is (fine|ok|okay|safe|good)|thank (you|god)|thanks)"
UNSURE = r"(im |i am )?(not (really )?sure|i (really )?(dont|do not) know|no idea|i have no idea)"


def clean(text, stage):
    """People speak differently than they write. This changes only clear, whole answers."""
    simple = " ".join(re.sub(r"[^\w\s]", " ", re.sub(r"['’]", "", text.lower())).split())
    if stage in ("asking", "confirm"):
        if re.fullmatch(UNSURE, simple):
            return "Not sure"
        if re.fullmatch(rf"(yes|yeah|yep|yup|correct|right|thats right|that is right|thats correct|that is correct)( {YES})*", simple):
            return "Yes"
        if re.fullmatch(rf"(no|nope|nah|not at all)( {NO})*", simple):
            return "No"
    if stage == "open":  # the first question asks for the policy, but most people tell their story. Leave a story alone
        if re.fullmatch(r"(no |sorry |um |uh |well )*(skip( it)?|i (dont|do not) (have|know) (it|that|them|my policy|my policy number|the number|one)( with me| right now| here)?|i cant find (it|them))", simple):
            return "Skip"
        spoken = re.sub(r"(?<=\d) (?=\d)", "", " ".join(DIGITS.get(w, w) for w in simple.split()))
        stage = "policy" if only_details(spoken) else stage
    if stage == "policy":
        if re.search(r"\b(skip|dont have (it|that|one)|do not have (it|that|one)|dont know (it|my)|cant find)\b", simple):
            return "Skip"
        words = [DIGITS.get(w, w) for w in simple.split()]
        joined = re.sub(r"(?<=\d) (?=\d)", "", " ".join(words))
        known = re.search(r"\b(?:s ?[db] ?)(\d{4}) ?(?:and )?(?:my )?(?:zip )?(?:code )?(?:is )?(\d{5})?\b", joined)
        if known:
            return f"SD-{known[1]}" + (f" {known[2]}" if known[2] else "")
        nine = re.search(r"\b(?:s ?[db] ?)?(\d{4})(\d{5})\b", joined)  # both numbers in one breath
        if nine:
            return f"SD-{nine[1]} {nine[2]}"
        return joined if re.search(r"(?<!\d)(\d{4}|\d{5})(?!\d)", joined) else text
    return text


def for_voice(text):
    """The same answer, in words that sound right on a phone."""
    for a, b in (("Hi, I'm the StormSense AI agent.", "Hi, this is StormSense AI. I'm an automated agent."), ("in danger, call 911 now. If you are safe,", "in danger, hang up and call 911 now. If you are safe,"),
                 ("The number looks like SD-1001.", "You can say them, or press the keys on your phone."), ("It looks like SD-1001.", "You can press the keys on your phone."),
                 ("It looks like SD-1001. You can also press Skip.", "You can press the keys on your phone, or say skip."), ("Write 0 if there is none", "Say zero if there is none"), ("Write none if it is dry", "Say none if it is dry"),
                 ("or press Skip", "or say skip"), ("You can also press Skip", "You can also say skip"),
                 ("Please write a few words", "Please say a few words"), ("send one more message", "say one more thing")):
        text = text.replace(a, b)
    text = re.sub(r"\bSD-(\d{4})\b", lambda m: "S D, " + ", ".join(m[1]), text)
    text = re.sub(r"\b911\b", "9 1 1", text)
    text = re.sub(r"claim number is (\d+)", lambda m: "claim number is " + ", ".join(m[1]), text)
    text = re.sub(r"•\s*(.+?)([.!?])?(?=\n|$)", r"\1.", text)
    return re.sub(r"[\[\]]", "", re.sub(r"\s*\n+\s*", " ", text)).strip()


def parts(text):
    """Cut the answer into short parts, so the voice can start before all of it is ready."""
    out = [""]
    for sentence in re.split(r"(?<=[.!?])\s+", for_voice(text)):
        if out[-1] and len(out[-1]) + len(sentence) > 140:
            out.append("")
        out[-1] = f"{out[-1]} {sentence}".strip()
    return out


def has_digits(text):
    return bool(re.search(r"\d{3}|(\b(zero|one|two|three|four|five|six|seven|eight|nine|oh|\d)\b\W*){4}", text.lower()))


BYE = "Thank you for calling StormSense AI. A person has your claim and will take it from here. Goodbye."


def is_goodbye(text):
    simple = " ".join(re.sub(r"[^\w\s]", " ", re.sub(r"['’]", "", text.lower())).split())
    return simple not in ("ok", "okay", "and") and bool(re.fullmatch(r"((no|nope|nah|yeah no|okay|ok|and|thank you( so much| very much)?|thanks|thats all|that is all|thats it|no (more )?questions|i dont|im good|nothing else|good ?bye|bye( bye)?|have a (good|nice) (day|night|one)) ?)+", simple))


def warm_up():
    """Load the listening model while the first words play."""
    try:
        ears()
    except Exception as error:
        print(f"The listening part did not start: {type(error).__name__}", flush=True)


def speak(text):
    """Words in, sound out (a WAV file). The words go in through a file, never as a command."""
    text = re.sub(r"[\[\]]", "", text)[:600].strip()
    if not text:
        raise ValueError("There is nothing to say")
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "say.wav")
        try:
            subprocess.run(["say", "-v", VOICE, "-r", "185", "-f", "-", "-o", out, "--data-format=LEI16@22050"], input=text.encode(), check=True, timeout=30, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            raise ValueError("The Mac voice did not work")
        with open(out, "rb") as f:
            return f.read()
