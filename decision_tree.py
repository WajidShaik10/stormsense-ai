"""StormSense AI rules: plain code, no AI.

1. Safety comes first.
2. Every problem is kept. The most serious one picks the category.
3. Every problem adds a job, so nothing is forgotten.
4. If a missing answer could change the result, a person decides.

The levels, jobs and the water limit are draft choices. The insurer must check them.
"""
import math

WATER_LIMIT_FEET = 2  # This much water, or more, is Moderate Loss.

SAFETY, PERSON = "Safety first", "Ask a person"
SEVERE, MAJOR, MODERATE, MINOR = "Severe Loss", "Major Loss", "Moderate Loss", "Minor Loss"
RANK = {MINOR: 1, MODERATE: 2, MAJOR: 3, SEVERE: 4, SAFETY: 5}

NEXT_STEP = {
    SEVERE: "An adjuster visits this house first. Hotel money today, after a person approves it.",
    MAJOR: "Home visit. Hotel money if they cannot stay, after a person approves it.",
    MODERATE: "Video call with a desk adjuster. Visit if needed.",
    MINOR: "Customer sends photos. A person checks the damage, the code works out a quote, and a person approves it.",
    PERSON: "A person calls back and finds out the missing facts.",
}

# Every claim in these categories gets this job, whatever the problem is.
CATEGORY_JOB = {
    SEVERE: ("Field adjuster", "Visit this house first"),
    MAJOR: ("Field adjuster", "Visit the house"),
    MODERATE: ("Desk adjuster", "Video call. Look for hidden damage in the walls and floor"),
}

# The agent asks every caller these. Answers: yes, no or unsure.
MUST_ASK = {
    "in_danger": "Is anyone hurt, trapped or in danger right now?",
    "fire_or_gas": "Is there fire, smoke, sparks or a smell of gas?",
    "water_near_electrics": "Is water touching outlets, wires or the fuse box?",
    "power_out": "Is the power out?",
    "destroyed": "Is the house destroyed? (Roof or walls gone)",
    "cannot_sleep_there": "Is it impossible to sleep there tonight?",
    "needs_power_for_medical": "Does anyone need power for medical equipment?",
}

# The agent marks these when the caller mentions them.
# name: (words, category, what the policy must cover, who does the job, the job)
ALSO = {
    "part_of_roof_gone": ("Part of the roof is gone", MAJOR, "wind", "Repair crew", "Cover the roof"),
    "roof_damaged": ("The roof is damaged", MODERATE, "wind", "Repair crew", "Check the roof"),
    "tree_on_house": ("A tree fell on the house", MAJOR, "wind", "Repair crew", "Remove the tree safely"),
    "wall_cracked_or_leaning": ("A wall is cracked or leaning", MAJOR, None, "Building engineer", "Check that the house is safe. Everyone stays out until then"),
    "sewage_inside": ("Sewage came inside", MAJOR, None, "Cleaning crew", "Clean the sewage. Nobody touches it"),
    "no_water_or_toilet": ("No clean water or working toilet", MAJOR, None, "Claims team", "Find a place where the family can stay"),
    "roof_leak": ("The roof is leaking", MODERATE, "wind", "Repair crew", "Stop the leak"),
    "ceiling_sagging": ("The ceiling is sagging", MODERATE, None, "Repair crew", "Make the ceiling safe. Stay out of that room"),
    "windows_or_doors_broken": ("Windows or doors are broken", MODERATE, "wind", "Repair crew", "Cover the windows and doors"),
    "heating_or_cooling_wet": ("Heating, cooling or water heater got wet", MODERATE, None, "Repair crew", "Check it. Do not turn it on before that"),
    "mold": ("There is mold", MODERATE, None, "Cleaning crew", "Check and remove the mold"),
    "wet_carpet_or_floor": ("The carpet or floor is wet", MINOR, None, "Customer", "Send photos of the floor, then dry it if it is safe"),
    "wet_walls": ("The walls are wet", MINOR, None, "Customer", "Send photos of the walls"),
    "furniture_damaged": ("Furniture or belongings are damaged", MINOR, None, "Customer", "Send photos and a list. Do not throw things away yet"),
    "food_spoiled": ("Food went bad", MINOR, None, "Customer", "Send a photo and a short list of the food"),
    "fence_or_shed": ("The fence or shed is damaged", MINOR, "wind", "Customer", "Send photos of the fence or shed"),
    "car_damaged": ("The car is damaged", MINOR, None, "Claims team", "Send this part to the car insurance team"),
}
COVERS = {"flood_covered": "flood", "wind_covered": "wind"}


def clean(facts):
    """A missing answer counts as 'unsure', never as 'no'. Bad values are refused."""
    unknown = set(facts) - set(MUST_ASK) - set(COVERS) - {"water_feet", "also"}
    if unknown:
        raise ValueError(f"Unknown fact: {', '.join(sorted(unknown))}")
    f = {name: facts.get(name, "unsure") for name in [*MUST_ASK, *COVERS]}
    for name, answer in f.items():
        if answer not in ("yes", "no", "unsure"):
            raise ValueError(f"{name} must be yes, no or unsure")
    water = facts.get("water_feet", "unsure")
    if water != "unsure" and (isinstance(water, bool) or not isinstance(water, (int, float))
                              or not math.isfinite(water) or water < 0):
        raise ValueError("water_feet must be 0 or more, or unsure")
    also = facts.get("also", [])
    if not isinstance(also, list) or any(not isinstance(a, str) or a not in ALSO for a in also):
        raise ValueError("also must be a list of known problems")
    return {**f, "water_feet": water, "also": also}


def both(a, b):
    if "no" in (a, b):
        return "no"
    return "yes" if a == b == "yes" else "unsure"


def all_checks(f):
    """Every rule as: words, answer, category, policy cover, [(who, job), ...]"""
    flip = {"yes": "no", "no": "yes", "unsure": "unsure"}
    water = f["water_feet"]
    deep = "unsure" if water == "unsure" else "yes" if water >= WATER_LIMIT_FEET else "no"
    some = "yes" if water != "unsure" and 0 < water < WATER_LIMIT_FEET else "no"
    hotel = ("Claims team", "Get hotel money approved by a person today")
    checks = [
        ("Someone is hurt, trapped or in danger", f["in_danger"], SAFETY, None,
         [("Caller", "Call 911 now")]),
        ("Fire, smoke, sparks or gas", f["fire_or_gas"], SAFETY, None,
         [("Caller", "Everyone leaves the house now. Call 911 from outside")]),
        ("Water is touching electrics and the power is on",
         both(f["water_near_electrics"], flip[f["power_out"]]), SAFETY, None,
         [("Caller", "Keep away from the water and the fuse box. Stay somewhere dry, or leave if there is a dry way out"),
          ("Caller", "Ask the power company to turn the power off. Call 911 if anyone is in the water")]),
        ("The house is destroyed", f["destroyed"], SEVERE, None,
         [hotel]),
        ("They cannot sleep there tonight", f["cannot_sleep_there"], MAJOR, None, [hotel]),
        ("Medical equipment has no power", both(f["needs_power_for_medical"], f["power_out"]), MAJOR, None,
         [("Claims team", "Ask how long the backup will last. Find a place with power today"), hotel]),
        (f"{WATER_LIMIT_FEET} feet of water or more", deep, MODERATE, "flood",
         [("Repair crew", "Pump out the water and dry the house, once the power is off")]),
        ("Water got into the electrics, and the power is out", both(f["water_near_electrics"], f["power_out"]),
         MODERATE, None, [("Electrician", "Check the electrics before the power comes back")]),
        (f"Less than {WATER_LIMIT_FEET} feet of water", some, MINOR, "flood",
         [("Customer", "Send photos that show how high the water came")]),
    ]
    for name in ALSO:
        words, category, cover, who, job = ALSO[name]
        checks.append((words, "yes" if name in f["also"] else "no", category, cover, [(who, job)]))
    return checks


def decide(facts):
    f = clean(facts)
    checks = all_checks(f)
    found = [c for c in checks if c[1] == "yes"]
    unsure = [c for c in checks if c[1] == "unsure"]

    damage = [c for c in found if c[2] != SAFETY]
    category = max((c[2] for c in damage), key=RANK.get, default=MINOR)
    # An unsure answer matters only if a yes there would make the category more serious.
    matters = [c for c in unsure if c[2] != SAFETY and RANK[c[2]] > RANK[category]]
    at_least = category
    if matters:
        category = PERSON

    safety = [c for c in found if c[2] == SAFETY]
    safety_unsure = [c for c in unsure if c[2] == SAFETY]
    if safety:
        result = SAFETY
        next_step = "Get everyone safe. Connect a person now. The claim comes after that."
    elif safety_unsure:
        result = PERSON
        next_step = "Connect a person now, not later. If anyone may be in danger, tell them to call 911."
    else:
        result, next_step = category, NEXT_STEP[category]

    pairs = [pair for c in safety for pair in c[4]]
    pairs += [CATEGORY_JOB[at_least]] if at_least in CATEGORY_JOB else []
    pairs += [pair for c in sorted(damage, key=lambda c: -RANK[c[2]]) for pair in c[4]]
    jobs = [{"who": who, "job": job} for who, job in dict.fromkeys(pairs)]

    notes = []
    if f["water_feet"] != 0 and f["power_out"] != "yes" and not safety:
        notes.append("Safety: keep away from the water until you know the power is off.")
    causes = {c[3] for c in damage}
    for name, cover in COVERS.items():
        if cover in causes and f[name] != "yes":
            state = "is missing" if f[name] == "no" else "is not checked yet"
            notes.append(f"Policy: {cover} cover {state}. A person must check it before promising any money.")
    if causes and not causes & set(COVERS.values()):
        notes.append("Policy: the cause is not clear yet. A person must check what the policy covers.")

    return {
        "result": result, "claim": category, "at_least": at_least, "next_step": next_step,
        "found": [{"words": c[0], "level": c[2]} for c in found],
        "missing": [{"words": c[0], "level": c[2]} for c in safety_unsure + matters],
        "jobs": jobs, "notes": notes, "causes": sorted(causes & set(COVERS.values())),
    }
