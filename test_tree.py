"""Run: python3 test_tree.py"""
import functools, itertools, json, pathlib
from decision_tree import *

# name: (result, claim category once everyone is safe)
KEY = {"The wet carpet": (MINOR, MINOR), "The family upstairs": (SAFETY, MODERATE), "The grandmother": (MAJOR, MAJOR),
       "The house is gone": (SEVERE, SEVERE), "The trapped father": (SAFETY, SEVERE), "Half a roof": (PERSON, PERSON),
       "Sleeping in the car": (MAJOR, MAJOR), "Exactly 2 feet": (MODERATE, MODERATE), "The bad phone line": (PERSON, PERSON),
       "No flood cover": (MODERATE, MODERATE), "Many small problems": (MINOR, MINOR), "The big tree": (MAJOR, MAJOR),
       "The smell of gas": (SAFETY, MINOR), "The dirty water": (MAJOR, MAJOR), "A week later": (MODERATE, MODERATE),
       "Everything at once": (MAJOR, MAJOR)}
families = json.loads(pathlib.Path(__file__).with_name("families.json").read_text())
assert [f["name"] for f in families] == list(KEY)
wrong = [(f["name"], decide(f["facts"])["result"], decide(f["facts"])["claim"]) for f in families
         if (decide(f["facts"])["result"], decide(f["facts"])["claim"]) != KEY[f["name"]]]
assert not wrong, wrong
print(f"All {len(KEY)} families are right")

names = list(MUST_ASK)
def facts(values, water, also=()):
    return dict(zip(names, values), water_feet=water, also=list(also), flood_covered="yes", wind_covered="yes")

@functools.lru_cache(None)
def possible(values, water, key, also=()):
    """What could the answer be, once every unsure answer is known?"""
    if water == "unsure":
        return possible(values, 0, key, also) | possible(values, 10, key, also)
    if "unsure" in values:
        i = values.index("unsure")
        return frozenset().union(*(possible(values[:i] + (v,) + values[i+1:], water, key, also) for v in ("yes", "no")))
    return frozenset([decide(facts(values, water, also))[key]])

count = 0
for also in [(), ("roof_leak",), ("tree_on_house",)]:
    for values in itertools.product(("yes", "no", "unsure"), repeat=len(names)):
        for water in (0, 0.1, 1.99, 2, 10, "unsure"):
            r = decide(facts(values, water, also))
            for key in ("result", "claim"):
                options = possible(values, water, key, also)
                assert r[key] == (next(iter(options)) if len(options) == 1 else PERSON), (key, facts(values, water, also))
            has = [j for j in r["jobs"] if (j["who"], j["job"]) in CATEGORY_JOB.values()]
            assert len(has) == (r["at_least"] != MINOR)  # one visit or video call, never forgotten or doubled
            count += 1
print(f"All {count:,} mixes of answers follow the rules")

# One more problem can never make a claim less serious or drop a job.
pairs = 0
for a, b in itertools.permutations(ALSO, 2):
    for water in (0, 3):
        one, two = (decide(facts(["no"] * 7, water, x)) for x in ([a], [a, b]))
        assert RANK[two["claim"]] >= RANK[one["claim"]] and all(j in two["jobs"] for j in one["jobs"] if (j["who"], j["job"]) not in CATEGORY_JOB.values())
        assert len(two["found"]) == len(one["found"]) + 1
        pairs += 1
everything = decide(facts(["no"] * 7, 0, ALSO))
assert len(everything["found"]) == len(everything["jobs"]) - 1 == len(ALSO)
print(f"All {pairs} pairs of problems keep every job")

# Check the safety messages.
gas = decide(families[12]["facts"]); wet = decide(families[1]["facts"])
assert "leaves the house" in gas["jobs"][0]["job"] and "fuse box" in wet["jobs"][0]["job"]
assert decide({})["result"] == PERSON and "now" in decide({})["next_step"]
for cover in ("no", "unsure"):
    assert any("flood" in n for n in decide({**facts(["no"] * 7, 3), "flood_covered": cover})["notes"])
for bad in ({"in_danger": "maybe"}, {"water_feet": -1}, {"water_feet": float("nan")}, {"water_feet": True},
            {"other": "yes"}, {"also": ["dragon"]}, {"also": "mold"}, {"also": [[]]}, {"in_danger": []}):
    try:
        decide(bad)
    except ValueError:
        continue
    raise AssertionError(f"Should refuse {bad}")
print("Safety messages, policy notes and bad answers are right")
