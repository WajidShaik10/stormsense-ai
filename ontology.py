"""The ontology: one shared map of the business. It says what things exist, how they connect, and what people may do to them.

- Things: customer, policy, home, claim, decision, storm text.
- Links: a claim is for a policy, a policy covers a home, a person decides on a claim.
- Actions: the only ways that staff can change something. app.py runs staff actions from this list, and from nowhere else.

The data stays in the same tables. This file only gives it business names, so people, code and AI talk about the same things.
"""
from collections import namedtuple

import claims
import damage
import storm_text

Thing = namedtuple("Thing", "name means")
Link = namedtuple("Link", "start words end")
Action = namedtuple("Action", "name on path run rule")

THINGS = [Thing("Customer", "The person who had the damage"), Thing("Policy", "What the insurance pays for"), Thing("Home", "The house in the storm"),
          Thing("Claim", "One family's story, facts and category"), Thing("Decision", "What a staff person decided, with their name"),
          Thing("Staff", "A person who signed in"), Thing("Storm text", "One warning before a storm")]

LINKS = [Link("Customer", "has", "Policy"), Link("Policy", "covers", "Home"), Link("Claim", "is for", "Policy"), Link("Claim", "is about", "Home"),
         Link("Staff", "helps with", "Claim"), Link("Staff", "makes", "Decision"), Link("Decision", "belongs to", "Claim"),
         Link("Staff", "sends", "Storm text"), Link("Storm text", "goes to", "Customer")]

ACTIONS = [Action("Get the next family", "Claim", "/next", claims.next_family, "The most urgent free family. Two people never get the same one"),
           Action("Take or give back a family", "Claim", "/take", claims.take, "Nobody can take a family without seeing who has it now"),
           Action("Work out a repair quote", "Claim", "/quote", claims.draft_quote, "Code does the math from the price list and the policy"),
           Action("Decide", "Decision", "/approve", claims.decide_item, "Never more than the policy allows. Old decisions are never changed"),
           Action("Send a storm text", "Storm text", "/storm-texts", storm_text.send, "Only to people who agreed, and never twice in 12 hours")]

RUN = {a.path: a.run for a in ACTIONS}


def the_map():
    """The kinds of things, without any customer data."""
    return {"things": [t._asdict() for t in THINGS], "links": [x._asdict() for x in LINKS],
            "actions": [{"name": a.name, "on": a.on, "rule": a.rule} for a in ACTIONS]}


def around(claim, everything=()):
    """One real claim, and every thing that is linked to it. Returns {things: [...], links: [...]}."""
    things, links = [], []

    def add(kind, key, title, facts=()):
        if not any(t["id"] == f"{kind} {key}" for t in things):
            things.append({"id": f"{kind} {key}", "kind": kind, "title": title, "facts": [str(f) for f in facts if f]})
        return f"{kind} {key}"

    def link(start, words, end):
        if (new := {"start": start, "words": words, "end": end}) not in links:
            links.append(new)

    policy, result = claim["policy"], claim["result"]
    me = add("Claim", claim["id"], f"Claim {claim['id']}", [result["result"], claim["urgent"]["why"], "By phone" if claim["phone"] else "By chat"])
    harm = damage.of_form(claim["form"], claim["also"])
    home = add("Home", claim["id"], f"Home in ZIP {policy['zip']}" if policy else "Home, address not known", [f"Damage score {harm['percent']}%", *[a["problem"] for a in claim["also"]]])
    link(me, "is about", home)
    if policy:
        paper = add("Policy", policy["number"], policy["number"], ["Active" if policy["active"] else "Not active", "Wind: " + ("yes" if policy["wind"] else "no"), "Flood: " + ("yes" if policy["flood"] else "no")])
        customer = add("Customer", policy["number"], policy["name"])
        link(customer, "has", paper)
        link(paper, "covers", home)
        link(me, "is for", paper)
        for other in everything:
            if other["id"] != claim["id"] and other["policy"] and other["policy"]["number"] == policy["number"]:
                link(add("Claim", other["id"], f"Claim {other['id']}", [other["result"]["result"]]), "is for", paper)
    if claim["holder"]:
        link(add("Staff", claim["holder"]["who"].casefold(), claim["holder"]["who"]), "helps with", me)
    names = {"call": "Called the family", "hotel": "Hotel money", "quote": "Repair quote"}
    for d in claim["history"]:
        what = {"approve": "approved", "refuse": "refused", "ask": "asked the customer", "done": ""}[d["choice"]]
        made = add("Decision", d["id"], f"{names[d['item']]} {what}".strip(), [f"${d['amount']:,}" if d["amount"] else ""])
        link(made, "belongs to", me)
        link(add("Staff", d["who"].casefold(), d["who"]), "makes", made)
    return {"id": claim["id"], "title": policy["name"] if policy else f"Claim {claim['id']}", "things": things, "links": links}


def view():
    """For the page: the map, and every real claim with its links."""
    everything = claims.all_claims()
    return {**the_map(), "claims": [around(c, everything) for c in everything]}
