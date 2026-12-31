# StormSense AI

[![Tests](https://github.com/WajidShaik10/stormsense-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/WajidShaik10/stormsense-ai/actions/workflows/tests.yml)

After a hurricane, thousands of families call their insurer at once. StormSense AI takes the first report by chat or phone call, and shows staff which family needs help first. A person makes every decision about money.

**See it: [stormsense-ai.vercel.app](https://stormsense-ai.vercel.app)** (a one-minute video and a short game)

![The chat page](docs/chat.jpg)

The insurer, the families and the policies are made up. Nobody uses it for real claims, and no real text or call is sent.

## Try it like this

> "A tree is on my roof and it is raining inside. We cannot live here. Do you pay for a hotel?"

1. The agent asks for the policy number, then the ZIP code. The caller can skip this.
2. The AI reads the story and picks out the facts. Each fact must have the caller's own words as proof.
3. Plain rules decide how bad the loss is and which jobs come next.
4. The claim appears on the staff page, with families in danger at the top.
5. A person approves or refuses the hotel money and the repair quote. The customer sees the answer.

## How it works

```mermaid
flowchart TD
    A[Customer: chat or phone call] --> B[Tool looks up the policy]
    B --> C[AI reads the story and gives proof for each fact]
    C --> D[Code checks that the proof is real]
    D --> E[Rules decide the category and the jobs]
    E --> F[Claim is saved]
    F --> G[Staff: the most urgent family first]
    G --> H[A person decides about money]
    H --> A
```

## The choices that matter

- **No proof, no fact.** Code drops a fact if the caller did not say those words.
- **The AI can raise an alarm, but it cannot cancel one.** Only a direct answer from the caller can say that nobody is in danger.
- **Rules decide, not the AI.** The same facts always give the same result.
- **Code guards the money.** Nobody can approve more than the policy allows, and old decisions are never changed.
- **If something breaks, the claim goes on.** If the AI or the policy tool does not answer, the agent asks short questions and a person checks later.

## What is inside

| Part | What it does | Files |
|---|---|---|
| Agent | Reads, asks, and saves the claim | `agent.py`, `graph.py` (LangGraph), `model.py` |
| Rules | Category, jobs and damage score | `decision_tree.py`, `damage.py`, `quote.py` |
| Policy tool | Finds a policy through MCP | `policy_server.py`, `mcp_client.py`, `policy_tool.py` |
| Phone call | Hears and speaks on your own computer | `voice.py`, `talk.py`, `call.html` |
| Staff | Sign in, claims, next family, storm texts | `staff.py`, `claims.py`, `storm_text.py`, `desk.html` |
| Customers | Sign in and see only their own claims | `customer.py`, `my.html` |
| Ontology | One map of things, links and actions | `ontology.py`, `map.html` |

![A customer's own claims](docs/my-claims.jpg)

## Run it

You need a Mac (the voice uses the Mac's own `say`) and Python 3.14.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-mac.txt
```

Choose an AI:

- **On your computer, free and private:** install [Ollama](https://ollama.com), then run `ollama pull qwen3:8b`.
- **Online, faster:** copy `ai.env.example` to `ai.env` and add a free Groq key. The story then goes to Groq, so use made-up stories only.

Start the app:

```bash
.venv/bin/python app.py
```

Open http://localhost:8770/chat. Made-up policies to try:

| Policy | ZIP code | What it shows |
|---|---|---|
| SD-1001 | 11111 | Wind and flood covered |
| SD-1002 | 22222 | No flood cover |
| SD-1003 | 33333 | The policy has ended |
| SD-1004 | 44444 | No wind cover |

For the staff page, open http://localhost:8770/desk. The first person makes the manager account.

## Tests

Each `test_*.py` file runs by itself, on a database that is thrown away:

```bash
for t in test_*.py; do STORM_AI=local .venv/bin/python $t || echo "FAILED: $t"; done
```

`exam_agent.py` and `exam_call.py` are exams with the real AI. They take longer, and the answers can change a little each time.

## What a real insurer would still need

- Its own private AI, under its own contract.
- Company sign in, and a code to the customer's phone before an account is made.
- An encrypted database, and a rule for deleting old claims.
- A real phone line, a real policy system, and a security test by an outside team.


## The website

https://stormsense-ai.vercel.app has the whole app: chat, call, customer page and staff pages. The login page shows two ready logins.

- **Every visitor gets a private copy.** The copy lives in the visitor's own browser, packed and signed. The server opens it for one request, does the work and forgets it. So many people can share one login, and nobody sees what another person wrote. See `online.py` and `online.js`.
- **Free AI with limits.** Three online AIs take turns. If all free limits are used up, the agent asks short yes and no questions instead.
- **The browser listens and speaks** on the call page, because the Mac voice is not there.

`build_online.py` puts the pages in `dist/`. `site/` has the front page. `make_start.py` makes the made-up families in `start.db`. On Vercel, import this repo, keep the Root Directory empty and add `GROQ_API_KEY`.

To try it on your own computer:

```bash
.venv/bin/python build_online.py && .venv/bin/python online.py
```

Every change runs all the tests on GitHub (`.github/workflows/tests.yml`). Vercel can wait for that check, called `tests`, before the website changes.

Built by Wajid Shaik.
