# PackProof Appeal Agent

A Fetch.ai uAgents chat-protocol agent that drafts marketplace return
appeals for cross-border sellers. A seller sends the case facts (waybill
number, packing time, what came back in the return parcel); the agent
replies with a ready-to-paste English appeal that lays out the timeline
and the PackProof evidence chain — burned-in waybill + timestamp packing
video, SHA-256 fingerprint, and the side-by-side return unboxing clip.

Built for Merry Shipmas (Fetch.ai Main + Nebius Power-Up). PackProof
itself is a packing-station evidence system: scan the waybill barcode,
recording starts automatically, the waybill number and timestamp are
burned into the video pixels, and footage is archived by waybill number
so sellers can prove what was actually packed when buyers dispute or
swap returns.

## How Nebius is used

The agent calls Nebius Token Factory's OpenAI-compatible inference API
(`https://api.tokenfactory.nebius.com/v1/`) to polish each appeal draft,
keeping every fact, waybill number, timestamp and hash unchanged. If no
`NEBIUS_API_KEY` is configured or a call fails, the agent falls back to a
local template so sellers always get a usable draft.

## What the seller sends

Structured lines or plain words both work:

```
waybill: SPXTH0123456789
packed: 2026-12-12 14:30
returned: 2026-12-15 09:10
dispute: empty-box
product: motorcycle LED light bar
platform: Shopee
```

Dispute types: `empty-box`, `swap-fake`, `wrong-item-claim`,
`damaged-claim`. Free text like "buyer sent back an empty box for
SPXTH0123456789" is parsed too. Send `help` for instructions.

## Run locally

```bash
pip install -r requirements.txt
export NEBIUS_API_KEY=<your key from https://tokenfactory.nebius.com/>
python3 agent.py
```

Without `NEBIUS_API_KEY` the agent still runs and answers with the
template draft. The key is read from the environment only — never
hardcode it or commit it.

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `NEBIUS_API_KEY` | — | Nebius Token Factory API key |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1/` | Token Factory endpoint |
| `NEBIUS_MODEL` | `moonshotai/Kimi-K2.5` | Model used for polishing |
| `AGENT_SEED` | — | Optional seed for a stable agent address |

## Verify the Nebius integration (10 calls)

```bash
export NEBIUS_API_KEY=<your key>
python3 run_10_calls.py
```

This runs 10 appeal generations with varied cases, prints how many were
served by Nebius, and writes `nebius_10_calls_log.json` (timestamps,
model, per-call status — no key material).

## Deploy on Agentverse

1. Create an Agentverse account at https://agentverse.ai and sign in.
2. Create a new **hosted agent** (Agents → Create Agent → Hosted), name
   it `packproof-appeal-agent`.
3. Paste the contents of `agent.py` into the hosted agent editor. Hosted
   agents already provide `uagents`; keep the `openai` import guarded by
   the environment (the code imports it lazily inside the Nebius call,
   and falls back to the template if anything is unavailable). If the
   hosted environment allows extra dependencies, `openai` is the only
   one needed.
4. In the agent's secrets/environment settings, add `NEBIUS_API_KEY`
   with your Token Factory key. Do not paste the key into the code.
5. Start the agent and confirm the chat protocol manifest is published
   (the code calls `agent.include(chat_proto, publish_manifest=True)`),
   which is what makes the agent discoverable and chattable on
   ASI:One / Agentverse.
6. Test it from ASI:One: open a chat with the agent, send `help`, then
   send a sample case (see above) and check the appeal draft comes back.
7. Run `run_10_calls.py` locally with the same key to log 10 successful
   Nebius inference calls for the Power-Up requirement.

Alternative: run `python3 agent.py` on your own machine — the agent is
created with `mailbox=True`, so once you connect the mailbox key shown
at startup to your Agentverse account, it is reachable the same way.

## Files

- `agent.py` — the uAgents chat-protocol agent (appeal drafting, Nebius
  polish with template fallback, seller-message parsing).
- `run_10_calls.py` — 10-call Nebius verification batch.
- `requirements.txt` — `uagents`, `openai`.
- `test_local.py` — offline tests for parsing and the template fallback.
