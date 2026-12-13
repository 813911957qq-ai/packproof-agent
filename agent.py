#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PackProof Appeal Agent — Fetch.ai uAgents chat-protocol agent.

What it does
------------
A seller sends the agent the facts of a disputed return (waybill number,
packing time, what came back). The agent replies with a ready-to-paste
English appeal draft for the marketplace (Shopee / TikTok Shop) that lays
out the timeline and the PackProof evidence chain: burned-in waybill +
timestamp video, SHA-256 fingerprint, and the side-by-side return
unboxing clip.

Model calls go to Nebius Token Factory (OpenAI-compatible API) when
NEBIUS_API_KEY is set. Without a key — or if the call fails — the agent
falls back to a local template, so it always produces a usable draft.

Environment variables
---------------------
NEBIUS_API_KEY   Nebius Token Factory API key (never hardcode it).
NEBIUS_BASE_URL  Optional. Default https://api.tokenfactory.nebius.com/v1/
NEBIUS_MODEL     Optional. Default moonshotai/Kimi-K2.5
AGENT_SEED       Optional agent seed phrase for a stable address.

Run locally:  python3 agent.py
Deploy:       see README.md (Agentverse hosted agent / mailbox).
"""

import os
import re
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

# ---------------------------------------------------------------------------
# Appeal drafting (core logic — importable and testable without the agent)
# ---------------------------------------------------------------------------

DISPUTES = {
    "empty-box": (
        "empty box returned",
        "the returned parcel contained only packing material and no product",
    ),
    "swap-fake": (
        "counterfeit/different item returned",
        "the returned item is not the product we shipped",
    ),
    "wrong-item-claim": (
        "buyer claims wrong item",
        "the buyer claims a different item was packed",
    ),
    "damaged-claim": (
        "buyer claims damage",
        "the buyer claims the item arrived damaged",
    ),
}

# Free-text keywords -> dispute key, so sellers can just describe the return.
_DISPUTE_KEYWORDS = [
    ("empty-box", ["empty box", "empty parcel", "only packing", "no product inside", "nothing inside"]),
    ("swap-fake", ["fake", "counterfeit", "different item", "swapped", "not the product", "imitation"]),
    ("damaged-claim", ["damaged", "broken", "cracked", "arrived damaged"]),
    ("wrong-item-claim", ["wrong item", "wrong product", "claims wrong"]),
]


def template_appeal(d: dict) -> str:
    """Build the appeal draft locally. `d` keys: waybill, dispute, platform,
    product, packed_at, returned_at, sha256."""
    title, desc = DISPUTES.get(
        d["dispute"], ("return dispute", "the return does not match what we shipped")
    )
    lines = [
        f"Appeal for order / waybill {d['waybill']} — {title}.",
        "",
        "Dear platform review team,",
        "",
        f"We respectfully appeal this return. Our packing-station video evidence shows that the "
        f"correct product ({d['product']}) was packed and sealed under waybill {d['waybill']} "
        f"at {d['packed_at']}. However, {desc}.",
        "",
        "Timeline:",
        f"- {d['packed_at']}: product packed and sealed on camera; waybill number and timestamp "
        f"burned into the video.",
    ]
    if d.get("returned_at"):
        lines.append(
            f"- {d['returned_at']}: return parcel received and unboxed on camera, with the "
            f"outbound packing clip shown side-by-side."
        )
    lines += [
        "",
        "Evidence chain:",
        f"1. Outbound packing video: waybill number and timestamp are burned into the video "
        f"pixels (not an editable overlay), recorded at {d['packed_at']}.",
        f"2. Tamper-proof fingerprint: SHA-256 {d['sha256']} for the outbound clip, matching "
        f"our archive index.",
    ]
    if d.get("returned_at"):
        lines.append(
            f"3. Return unboxing video: recorded at {d['returned_at']}, with the outbound clip "
            f"shown side-by-side during unboxing."
        )
    lines += [
        "",
        "We request that the refund be reversed / the return be rejected based on this evidence. "
        "The full evidence pack (outbound clip, unboxing clip, and record sheet) is attached and "
        "can be re-exported by waybill number at any time.",
        "",
        "Thank you for your review.",
        f"— Seller, via PackProof (platform: {d['platform']})",
    ]
    return "\n".join(lines)


def nebius_polish(text: str) -> str | None:
    """Polish the draft with a Nebius Token Factory model.

    Returns None when no API key is configured or the call fails, so the
    caller can fall back to the template. The key is read from the
    environment only — never hardcode it.
    """
    api_key = os.environ.get("NEBIUS_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI

        client = OpenAI(
            base_url=os.environ.get(
                "NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/"
            ),
            api_key=api_key,
        )
        completion = client.chat.completions.create(
            model=os.environ.get("NEBIUS_MODEL", "moonshotai/Kimi-K2.5"),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You rewrite marketplace seller appeals. Keep every fact, "
                        "waybill number, timestamp and hash exactly unchanged. "
                        "Make the text concise, polite and persuasive, in English."
                    ),
                },
                {"role": "user", "content": text},
            ],
            temperature=0.2,
        )
        polished = completion.choices[0].message.content
        return polished.strip() if polished else None
    except Exception:
        return None


def generate_appeal(d: dict) -> tuple[str, str]:
    """Return (appeal_text, source) where source is 'nebius' or 'template'."""
    draft = template_appeal(d)
    polished = nebius_polish(draft)
    if polished:
        return polished, "nebius"
    return draft, "template"


# ---------------------------------------------------------------------------
# Parsing seller messages
# ---------------------------------------------------------------------------

_FIELD_RE = re.compile(
    r"(waybill|packed|returned|dispute|product|sha256|platform)\s*[:：]\s*([^\n;]+)",
    re.IGNORECASE,
)
_WAYBILL_RE = re.compile(r"\b(?:SPX[A-Z]{2}|[A-Z]{2,4})\d{8,}\b", re.IGNORECASE)


def parse_seller_input(text: str) -> dict:
    """Extract appeal fields from a seller's chat message.

    Accepts structured lines (``waybill: SPXTH...``) and falls back to
    free-text heuristics (waybill pattern, dispute keywords).
    """
    fields = {k.lower(): v.strip() for k, v in _FIELD_RE.findall(text)}

    waybill = fields.get("waybill", "")
    if not waybill:
        m = _WAYBILL_RE.search(text)
        waybill = m.group(0).upper() if m else ""

    dispute = fields.get("dispute", "").lower().replace(" ", "-")
    if dispute not in DISPUTES:
        lowered = text.lower()
        dispute = "empty-box"
        for key, words in _DISPUTE_KEYWORDS:
            if any(w in lowered for w in words):
                dispute = key
                break

    return {
        "waybill": waybill,
        "dispute": dispute,
        "platform": fields.get("platform", "Shopee"),
        "product": fields.get("product", "the ordered product"),
        "packed_at": fields.get("packed", "the time shown in the burned-in timestamp"),
        "returned_at": fields.get("returned", ""),
        "sha256": fields.get("sha256", "(see record sheet)"),
    }


HELP_TEXT = (
    "I draft marketplace return appeals from your PackProof evidence. "
    "Send me the case facts, for example:\n\n"
    "waybill: SPXTH0123456789\n"
    "packed: 2026-12-12 14:30\n"
    "returned: 2026-12-15 09:10\n"
    "dispute: empty-box\n"
    "product: motorcycle LED light bar\n"
    "platform: Shopee\n\n"
    "Dispute types: empty-box, swap-fake, wrong-item-claim, damaged-claim. "
    "You can also just describe what came back in plain words."
)


# ---------------------------------------------------------------------------
# uAgents chat protocol
# ---------------------------------------------------------------------------

agent = Agent(
    name="packproof-appeal-agent",
    seed=os.environ.get("AGENT_SEED"),
    port=8000,
    mailbox=True,
)

chat_proto = Protocol(spec=chat_protocol_spec)


@chat_proto.on_message(ChatMessage)
async def handle_message(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id
        ),
    )
    text = "".join(
        item.text for item in msg.content if isinstance(item, TextContent)
    ).strip()
    ctx.logger.info(f"Received message from {sender}: {text[:120]}")

    if not text or text.lower() in {"help", "hi", "hello", "start"}:
        reply = HELP_TEXT
    else:
        facts = parse_seller_input(text)
        if not facts["waybill"]:
            reply = (
                "I could not find a waybill number in your message — the appeal "
                "needs it to reference the evidence.\n\n" + HELP_TEXT
            )
        else:
            appeal, source = generate_appeal(facts)
            ctx.logger.info(
                f"Appeal generated for {facts['waybill']} via {source}"
            )
            reply = (
                f"Here is your appeal draft for waybill {facts['waybill']} "
                f"(generated via {'Nebius Token Factory' if source == 'nebius' else 'local template'}). "
                f"Attach the PackProof evidence pack when you submit it:\n\n{appeal}"
            )

    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )


@chat_proto.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"Acknowledgement from {sender} for {msg.acknowledged_msg_id}")


agent.include(chat_proto, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
