"""Tests the phone voice, with the Mac's voice as the caller. Run: .venv/bin/python test_voice.py"""
import subprocess, tempfile, pathlib, io, wave
import voice
from policy_tool import read_details

# What people say is changed only when the whole answer is clear.
for stage, said, want in [("asking", "Yes.", "Yes"), ("asking", "Yeah, that's right.", "Yes"), ("asking", "No, we're all safe.", "No"), ("asking", "I'm not sure.", "Not sure"),
                          ("confirm", "That is correct", "Yes"), ("asking", "No, but I smell gas.", "No, but I smell gas."), ("asking", "Yes, my mother is trapped", "Yes, my mother is trapped"),
                          ("asking", "We're safe but the house is burning", "We're safe but the house is burning"), ("asking", "No, help!", "No, help!"),
                          ("open", "No.", "No."), ("done", "Yes.", "Yes."), ("policy", "I don't have it with me.", "Skip"), ("policy", "How long does it take?", "How long does it take?")]:
    assert voice.clean(said, stage) == want, (said, voice.clean(said, stage))
for said, want in {"SD1001, and my ZIP code is 11111.": ("SD-1001", "11111"), "S D one oh oh one, one one one one one": ("SD-1001", "11111"), "SD-1002-22222": ("SD-1002", "22222"),
                   "My policy number is SD 1 0 0 4": ("SD-1004", None), "1001": ("SD-1001", None), "3 3 3 3 3": (None, "33333"), "SD-1002 2222222": ("SD-1002", None)}.items():
    got = read_details(voice.clean(said, "policy"), True); assert got == want, (said, got)
assert all(map(voice.is_goodbye, ["No, thank you. Bye.", "No.", "That's all, thanks"])) and not any(map(voice.is_goodbye, ["Okay.", "No one came yet", "Is my car covered?", "No, the water is rising", ""]))

# At the start the caller may say the policy number, or skip it. A story is never changed.
for said, want in {"My policy number is S D one oh oh one and my zip code is one one one one one": "SD-1001 11111", "SD 1001.": "SD-1001", "I don't have it with me.": "Skip", "No, I don't have it": "Skip", "I don't know my policy number": "Skip"}.items():
    assert voice.clean(said, "open") == want, (said, voice.clean(said, "open"))
for said in ("I don't have it, a tree fell on my house", "A tree fell on my house in 2019", "SD-1001 and my dad is trapped", "No, my dad is hurt"): assert voice.clean(said, "open") == said, said

# The spoken answer has no signs that sound wrong.
spoken = " ".join(voice.parts("Thank you, Ana.\n\nAbout your policy:\n• Your policy SD-1001 covers wind damage.\n• You pay the first $1,000.\n\nYour claim number is 12."))
assert "•" not in spoken and "S D, 1, 0, 0, 1" in spoken and "claim number is 1, 2." in spoken, spoken
long = "This is one sentence about the storm. " * 12; assert all(len(p) <= 160 for p in voice.parts(long)) and " ".join(voice.parts(long)) == long.strip()

# Speaking and listening, for real. Words that look like a command are only words.
assert voice.speak("Hello from StormSense AI")[:4] == b"RIFF" and voice.speak("-o /tmp/x [[volm 0]] hello")[:4] == b"RIFF"
def caller(text):
    f = pathlib.Path(tempfile.mkdtemp()) / "a.wav"; subprocess.run(["say", "-v", "Samantha", "-o", str(f), "--data-format=LEI16@16000", text], check=True); return f.read_bytes()
r = voice.hear(caller("A tree fell on my roof and rain is coming inside.")); assert r["sure"] and "tree fell on my roof" in r["text"].lower(), r
r = voice.hear(caller("I smell gas and my mother is trapped.")); assert "gas" in r["text"] and "trapped" in r["text"], r
o = io.BytesIO(); w = wave.open(o, "wb"); w.setparams((1, 2, 16000, 0, "NONE", "")); w.writeframes(bytes(64000)); w.close()
assert voice.hear(o.getvalue()) == {"text": "", "sure": False}
for bad in (b"", b"hello", voice.speak("hi")):  # the last one has the wrong speed
    try: voice.hear(bad); raise SystemExit("bad sound was accepted")
    except ValueError: pass
print("All voice tests pass")
