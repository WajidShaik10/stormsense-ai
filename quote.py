"""Works out a repair quote. Plain math, no AI. All prices are made up.

A person sees the damage and writes how much there is, and what caused it.
This code finds the price, checks the policy and takes off the deductible.
"""
# name: (words, unit, price in dollars, problems that suggest it)
PRICES = {
    "roof": ("Repair the roof", "square feet", 12, ("part_of_roof_gone", "roof_leak", "roof_damaged")),
    "tree": ("Remove a tree", "trees", 900, ("tree_on_house",)),
    "windows": ("Replace windows or doors", "windows or doors", 450, ("windows_or_doors_broken",)),
    "walls": ("Repair walls or ceilings", "square feet", 4, ("wet_walls", "ceiling_sagging", "water")),
    "floor": ("Replace carpet or floor", "square feet", 6, ("wet_carpet_or_floor", "water")),
    "drying": ("Dry out rooms", "rooms", 600, ("water",)),
    "sewage": ("Clean sewage", "rooms", 1200, ("sewage_inside",)),
    "mold": ("Remove mold", "rooms", 800, ("mold",)),
    "heating": ("Replace heating or cooling", "machines", 3500, ("heating_or_cooling_wet",)),
    "fence": ("Repair the fence", "feet", 35, ("fence_or_shed",)),
    "belongings": ("Belongings and food", "dollars, from the list", 1, ("furniture_damaged", "food_spoiled")),
}
CAUSES = {"wind": "Wind", "flood": "Flood", "other": "Something else"}
SEEN = {"photos": "photos", "video": "a video call", "visit": "a home visit"}


def suggest(facts):
    """Which lines fit the customer's story? Only a start. The person decides."""
    problems = set(facts.get("also", []))
    water = facts.get("water_feet")
    if isinstance(water, (int, float)) and water > 0:
        problems.add("water")
    return [name for name, line in PRICES.items() if problems & set(line[3])]


def work_out(lines, seen, policy):
    """Every step of the math, so that a person can check it."""
    if not isinstance(seen, str) or seen not in SEEN:
        raise ValueError("Choose how you saw the damage.")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Write at least one amount of damage.")
    done, rows = set(), []
    for line in lines:
        name, amount, cause = (line.get(k) for k in ("name", "amount", "cause")) if isinstance(line, dict) else (None,) * 3
        if not isinstance(name, str) or name not in PRICES or (name, str(cause)) in done:
            raise ValueError("Each repair can be listed once.")
        words, unit, price, _ = PRICES[name]
        if type(amount) is not int or not 1 <= amount <= 50_000:
            raise ValueError(f"{words}: write a whole number from 1 to 50,000.")
        if not isinstance(cause, str) or cause not in CAUSES:
            raise ValueError(f"{words}: choose what caused it.")
        done.add((name, str(cause)))
        rows.append({"name": name, "words": words, "unit": unit, "amount": amount, "price": price, "cause": cause,
                     "cost": amount * price, "covered": cause in ("wind", "flood") and bool(policy[cause])})
    covered = sum(r["cost"] for r in rows if r["covered"])
    return {"rows": rows, "seen": seen, "covered": covered, "not_covered": sum(r["cost"] for r in rows) - covered,
            "deductible": policy["deductible"], "pays": max(0, covered - policy["deductible"])}


def for_customer(quote):
    """The quote in plain words."""
    text = f"A person approved your repair quote. Covered repairs cost ${quote['covered']:,}. "
    if quote["pays"]:
        text += f"You pay the first ${quote['deductible']:,}, and your insurance pays ${quote['pays']:,}."
    elif quote["covered"]:
        text += f"This is not more than your deductible of ${quote['deductible']:,}, so your insurance pays $0."
    else:
        text += "So your insurance pays $0."
    missing = [f"{r['words'].lower()} (${r['cost']:,})" for r in quote["rows"] if not r["covered"]]
    return text + (f" Not covered by your policy: {', '.join(missing)}." if missing else "")
