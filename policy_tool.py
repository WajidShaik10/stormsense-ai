"""Find a policy and say what it covers. The agent reaches find_policy through MCP: see policy_server.py.

policies.json is made up. In a real company, only find_policy would change: it would call their system.
"""
import json
import pathlib
import re

FILE = pathlib.Path(__file__).with_name("policies.json")


def read_details(text, asked=False):
    """Find a policy number like SD-1001 and a 5 digit ZIP code.

    People write SD-1001, SD - 1001, sd 1001 or S.D. 1001. If we just asked, 1001 alone is fine too.
    """
    number = re.search(r"\bS\W{0,2}D\W{0,3}(\d{4})(?!\d)", text, re.I)
    if not number and asked:
        number = re.search(r"(?<![\d-])(\d{4})(?!\d)", text)
    rest = text.replace(number[0], " ", 1) if number else text
    zip_code = re.search(r"(?<!\d)\d{5}(?!\d)", rest)
    return (f"SD-{number[1]}" if number else None), (zip_code[0] if zip_code else None)


def only_details(text):
    """True if the message is only a policy number or a ZIP code, with small words around it. A story is not."""
    if not re.search(r"\d{4}", text):
        return False
    rest = re.sub(r"\b(s ?[db]|s|d|hi|hello|hey|yes|yeah|okay|ok|sure|um|uh|so|its|it|is|my|the|and|here|policy|number|zip|code|with|in|are|you|go|thanks|thank|please)\b|\d", " ", re.sub(r"[^\w\s]", " ", text.lower().replace("'", "")))
    return not rest.strip()


def find_policy(number, zip_code):
    """Both must match. We never say which one was wrong, so nobody can fish for policies."""
    for policy in json.loads(FILE.read_text()):
        if policy["number"] == number and policy["zip"] == zip_code:
            return policy
    return None


def cover_answers(policy):
    """Turn a policy into the two facts that the rules need."""
    if not policy or not policy["active"]:
        return {"wind_covered": "unsure", "flood_covered": "unsure"}
    return {"wind_covered": "yes" if policy["wind"] else "no", "flood_covered": "yes" if policy["flood"] else "no"}


def explain(policy, topic):
    """One plain answer from the policy. The numbers come from the policy, never from the AI."""
    if topic == "amount":
        return "I cannot tell you the amount yet. An adjuster must see the damage first."
    if topic == "time":
        return "A person will call you back. I do not have an exact time, because families in danger go first."
    if topic == "car":
        return "Car damage is not part of a home policy. A person will pass it to the car insurance team."
    if not policy:
        return "I can check hotel help when I have your policy." if topic == "hotel" else "I can check that when I have your policy."
    if not policy["active"]:
        return "There is a problem with the dates on this policy, so a person must check it with you."
    if topic in ("wind", "flood"):
        if policy[topic]:
            return f"Your policy covers {topic} damage."
        return f"I do not see {topic} cover on your policy. This is not a final answer. A person will check it with you."
    if topic == "deductible":
        return f"You pay the first ${policy['deductible']:,} of the repair. This is called the deductible."
    if topic == "hotel":
        if policy["hotel_limit"]:
            return (f"Your policy can help with a hotel, up to ${policy['hotel_limit']:,} in total, "
                    "if covered damage means you cannot stay at home. A person must approve it first.")
        return "I do not see hotel help on your policy. A person will check other ways to help."
    return "I do not know that, so a person will answer it."
