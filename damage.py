"""The damage meter: a rough score from 0 to 100, so staff can see how bad a home is at a glance.

Plain rules, no AI. The points are made up for this demo. The score never decides money or the category.
"""
from decision_tree import ALSO, MUST_ASK

POINTS = {"part_of_roof_gone": 30, "tree_on_house": 30, "wall_cracked_or_leaning": 25, "sewage_inside": 15, "roof_leak": 20, "roof_damaged": 10,
          "ceiling_sagging": 10, "windows_or_doors_broken": 10, "heating_or_cooling_wet": 10, "mold": 5,
          "wet_carpet_or_floor": 5, "wet_walls": 5, "furniture_damaged": 5}  # food, fence, car and "no water" are not damage to the house
PER_FOOT, MOST_WATER = 10, 50
MOST = 95  # only a destroyed house is 100


def score(facts):
    """Returns the percentage and the reasons for it."""
    if facts.get("destroyed") == "yes":
        return {"percent": 100, "parts": [{"words": "The house is destroyed", "points": 100}]}
    parts = [{"words": ALSO[name][0], "points": POINTS[name]} for name in facts.get("also", []) if name in POINTS]
    feet = facts.get("water_feet")
    if isinstance(feet, (int, float)) and feet > 0:
        parts.append({"words": f"{feet:g} {'foot' if feet == 1 else 'feet'} of water", "points": max(5, min(MOST_WATER, round(feet * PER_FOOT)))})
    if facts.get("water_near_electrics") == "yes":
        parts.append({"words": "Water got into the electrics", "points": 10})
    parts.sort(key=lambda p: -p["points"])
    return {"percent": min(MOST, sum(p["points"] for p in parts)), "parts": parts}


def of_form(form, also):
    """The same score, from the form that the pages show."""
    names, facts = {a[0]: name for name, a in ALSO.items()}, {}
    for row in form:
        for name, question in MUST_ASK.items():
            if row["question"] == question:
                facts[name] = row["answer"]
        if row["question"].startswith("How deep"):
            try:
                facts["water_feet"] = float(row["answer"])
            except ValueError:  # not said, or not sure
                pass
    return score({**facts, "also": [names[a["problem"]] for a in also if a["problem"] in names]})
