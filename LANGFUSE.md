# StormSense AI: what each tool does

- **LangGraph** runs the steps in the right order and saves the chat.
- **LangChain** carries the message to the AI and brings the answer back. It did not make the agent smarter.
- **MCP** looks up the policy.
- **Voice** (the Call page): Whisper turns the caller's words into text, the Mac's own voice reads the answer. Same LangGraph agent. The voice stays on this Mac. Langfuse, if it is on, gets the text of the AI step, not the sound.
- **Langfuse** writes down what happened: each step, how long it took, and what the AI answered.

Langfuse does not say if an answer is right or wrong. You look and decide.

## Switch Langfuse on (you do this)

1. Open https://us.cloud.langfuse.com and make a free account. No credit card.
2. Make a project. Name it StormSense AI.
3. Go to Settings, then API Keys. Make new keys.
4. Open the file `langfuse.env` (copy it from `langfuse.env.example`). Put the public key and the secret key after the `=` signs. Save.
5. Stop the app and start it again. It should say "Langfuse is on".
6. Send one chat message. Then open Tracing in Langfuse.

Never paste the keys in a chat.

## What to look at first

Open one "StormSense AI message", then open "ChatOpenAI". You see the customer's words, the AI's answer and the time.

## What is sent

- Sent: step names, times, the chat's ID, and the text of the AI step.
- Hidden first: policy numbers, ZIP codes, emails, phone numbers.
- Not sent: the saved chat, the policy, the claim.
- **Names and street addresses in a message are not hidden.** Use made-up customers only.

## Start it by hand

    .venv/bin/python app.py

Langfuse lives only in `.venv`, so your other Python projects did not change.
