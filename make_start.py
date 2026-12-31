"""Makes start.db: the made-up families and the two ready logins that every online visitor starts with.
The real agent talks to every family, with the AI on this computer. Run: STORM_AI=local python make_start.py"""
import os
import pathlib
import sqlite3
import tempfile

FOLDER = tempfile.TemporaryDirectory()
FILE = pathlib.Path(FOLDER.name) / "start.db"
os.environ["STORMDESK_DB"] = str(FILE)
import claims  # noqa: E402
import customer  # noqa: E402
import staff  # noqa: E402
from graph import build, send  # noqa: E402
from online import CUSTOMER, START, STAFF  # noqa: E402
from talk import react  # noqa: E402

# id, minutes before the newest one, policy, the story, and the answers if the agent asks about these words
FAMILIES = [
    ("chat-ana", 52, "SD-1001 11111", "A tree fell on my roof and it is raining inside. We cannot sleep here. Do you pay for a hotel?", {"power out": "yes"}),
    ("chat-ben", 38, "SD-1002 22222", "The wind broke two windows and my fence is down.", {}),
    ("chat-david", 27, "SD-1004 44444", "We have about 1 foot of water downstairs. The carpet and the sofa are wet.", {"power out": "yes"}),
    ("chat-chloe", 15, "SD-1003 33333", "Only my shed blew away, the house is fine.", {}),
    ("call-mom", 6, "skip", "Mom uses an oxygen machine and we lost electricity last night.", {"oxygen": "yes", "machine": "yes", "power": "yes"}),
    ("chat-gas", 0, "SD-1002 22222", "I smell gas near the stove and my son feels dizzy.", {"gas": "yes", "danger": "yes", "hurt": "yes"}),
]


def main():
    graph = build(warm=react)
    for chat, _, policy, story, answers in FAMILIES:
        answer, text = send(graph, chat, "")["answer"], story
        for _ in range(16):
            answer = send(graph, chat, text)["answer"]
            if answer["done"]:
                break
            last = answer["say"].lower()
            text = policy if "policy number" in last or "zip code" in last else "yes" if "did i get" in last or "is this right" in last or "is that right" in last else next((a for w, a in answers.items() if w in last.split("\n")[-1]), "no")
        print(f"{chat}: {answer['result'] and answer['result']['result']}, claim {answer['claim']}\n   last words: {answer['say'][:150]!r}")
    staff.first(STAFF["name"], STAFF["password"])
    customer.new(CUSTOMER)
    # A person has already approved the hotel for the first family, so the customer page has good news.
    claim = next(c for c in claims.all_claims() if c["id"] == 1)
    item = next(i for i in claim["items"] if i["item"] == claims.HOTEL)
    claims.decide_item({"claim": 1, "item": claims.HOTEL, "choice": "approve", "who": STAFF["name"], "amount": 1200, "words": "A tree is on the roof. Four nights.",
                        "version": claim["version"], "heard": sum(m["who"] == "customer" for m in claim["messages"]), "last": item["last"] and item["last"]["id"]})
    db = sqlite3.connect(FILE)
    for number, (chat, minutes, *_) in enumerate(FAMILIES, 1):
        db.execute("UPDATE claims SET created = (SELECT strftime('%Y-%m-%dT%H:%M:%S+00:00', max(created), ?) FROM claims) WHERE chat = ?", (f"-{minutes} minutes", chat))
    db.execute("DELETE FROM taking")
    db.execute("DELETE FROM signed_in")
    db.execute("DELETE FROM customer_signed_in")
    db.execute("DELETE FROM staff_log WHERE act = 'signed in'")
    db.commit()
    db.execute("VACUUM")
    db.close()
    START.write_bytes(FILE.read_bytes())
    print(f"{START.name}: {START.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
