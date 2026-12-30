"""Tests the damage meter. Run: python3 test_damage.py"""
from damage import MOST, POINTS, of_form, score
from decision_tree import ALSO
from agent import Chat

p = lambda **f: score(f)["percent"]
assert set(POINTS) <= set(ALSO)
assert p() == 0 and p(also=["fence_or_shed", "car_damaged", "food_spoiled"]) == 0
assert p(also=["tree_on_house"]) == 30 and p(also=["tree_on_house", "roof_leak"]) == 50
assert p(water_feet=3) == 30 and p(water_feet=0.1) == 5 and p(water_feet=20) == 50 and p(water_feet="unsure") == 0
assert p(destroyed="yes") == 100 and p(destroyed="unsure") == 0
assert p(also=list(POINTS), water_feet=9, water_near_electrics="yes") == MOST  # never 100 while the house stands
for name in POINTS:  # one more problem never lowers the meter
    assert p(also=["tree_on_house", name], water_feet=2) >= p(also=["tree_on_house"], water_feet=2)

# The real form from the agent gives the same number as the facts.
c = Chat(); c.facts = {"water_feet": 2, "water_near_electrics": "yes"}; c.also = {"tree_on_house": "a tree"}; c.proof = {"water_feet": "2 feet", "water_near_electrics": "outlets"}
a = c.say("x"); assert of_form(a["form"], a["also"])["percent"] == 60, (a["form"], a["also"])
c.facts["destroyed"] = "yes"; c.proof["destroyed"] = "gone"; a = c.say("x"); assert of_form(a["form"], a["also"])["percent"] == 100
print("All damage meter tests pass")
