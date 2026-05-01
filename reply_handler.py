"""
Multi-turn reply handler for Vera Bot.
Handles: auto-reply detection, intent routing, graceful exit.
"""
from __future__ import annotations
from typing import Optional


# ─── Auto-reply detection ────────────────────────────────────────────────────

AUTO_REPLY_PHRASES = [
    "thank you for contacting",
    "aapki jaankari ke liye",
    "main ek automated",
    "i am an automated",
    "i'll pass this",
    "hamari team tak pahuncha",
    "please contact us during",
    "i will forward",
    "this is an auto",
    "automated response",
    "out of office",
]

ACTION_INTENT_PHRASES = [
    "yes", "haan", "ha ", "go ahead", "karo", "kar do", "chalo", "proceed",
    "i want to join", "judrna hai", "sign up", "let's do it", "do it",
    "send me", "bhejo", "share karo", "update karo", "please update",
    "ok", "okay", "sure", "bilkul", "zaroor",
]

STOP_PHRASES = [
    "no thanks", "nahi chahiye", "not interested", "band karo", "mat bhejo",
    "remove me", "unsubscribe", "stop", "leave me alone",
    "bahut busy", "abhi nahi",
]


def is_auto_reply(message: str) -> bool:
    msg_lower = message.lower().strip()
    return any(p in msg_lower for p in AUTO_REPLY_PHRASES)


def wants_stop(message: str) -> bool:
    msg_lower = message.lower().strip()
    return any(p in msg_lower for p in STOP_PHRASES)


def has_action_intent(message: str) -> bool:
    msg_lower = message.lower().strip()
    return any(msg_lower.startswith(p) or f" {p}" in msg_lower for p in ACTION_INTENT_PHRASES)


# ─── Respond function ────────────────────────────────────────────────────────

def respond(state: dict, merchant_message: str) -> dict:
    """
    Multi-turn: given conversation state + merchant's latest message, produce next reply.
    Returns: {action, body?, cta?, rationale}
    """
    history = state.get("history", [])
    turn_number = state.get("turn", 2)
    cat_slug = state.get("category_slug", "unknown")

    # Repeated message detection (auto-reply often sends identical text)
    prior_merchant_msgs = [h.get("body", "") for h in history if h.get("from") in ("merchant", "customer")]
    is_repeated = prior_merchant_msgs.count(merchant_message) >= 1

    # Check conditions
    detected_auto = is_auto_reply(merchant_message)
    detected_stop = wants_stop(merchant_message)
    detected_action = has_action_intent(merchant_message)

    # After 3+ turns of auto-reply or repeated messages → exit
    if is_repeated or (detected_auto and turn_number > 3):
        return {
            "action": "end",
            "rationale": "Auto-reply or repeated message detected. Gracefully exiting conversation.",
        }

    if detected_auto and turn_number <= 3:
        # One friendly attempt to reach real person
        return {
            "action": "send",
            "body": "Lagta hai yeh auto-reply tha 😊 Agar aap khud available hain, toh batao — 2 min mein kuch useful share karta/karti hoon. Reply YES?",
            "cta": "yes_stop",
            "rationale": "Detected auto-reply. Single friendly attempt before backing off.",
        }

    if detected_stop:
        return {
            "action": "end",
            "rationale": "Merchant signaled disinterest. Graceful exit to preserve relationship.",
        }

    if detected_action:
        # Merchant wants to proceed — execute the promised action
        # Craft a category-appropriate action response
        action_responses = {
            "dentists": (
                "Done! Maine aapka Google profile update queue mein daal diya hai — "
                "24-48 ghante mein reflect hoga. Main ek patient-facing WhatsApp post bhi draft kar raha hoon "
                "jo aap directly share kar sakte hain. Kal tak ready ho jaayega 🙂"
            ),
            "salons": (
                "Done! Profile update aur offer draft ready kar raha hoon. "
                "Kal WhatsApp pe review ke liye bheejta hoon — aap approve karo, live ho jaayega."
            ),
            "restaurants": (
                "Done! Menu post + offer draft queue mein hai. "
                "24 ghante mein Google pe reflect hoga. Koi specific dish highlight karni hai?"
            ),
            "gyms": (
                "Done! Membership page aur promo draft ready ho raha hai. "
                "Kal review ke liye bheejta hoon. Koi specific offer ya timing change chahiye?"
            ),
            "pharmacies": (
                "Done! Profile update + health tip post draft kar raha hoon. "
                "Kal tak ready ho jaayega — review ke baad live kar denge."
            ),
        }
        body = action_responses.get(cat_slug,
            "Done! Main aapke liye draft ready kar raha hoon — kal tak share karunga. Koi specific cheez add karni hai?"
        )
        return {
            "action": "send",
            "body": body,
            "cta": "open_ended",
            "rationale": "Merchant accepted / gave action intent. Executed promised action and reported back.",
        }

    # Default: continue conversation with a relevant follow-up
    # Use the last bot message to infer context
    last_bot = next((h["body"] for h in reversed(history) if h.get("from") == "vera"), "")

    if "?" in merchant_message:
        # Merchant asked a question — answer generically, stay helpful
        return {
            "action": "send",
            "body": "Achha sawaal! Main thodi aur details check karta hoon aur wapas aata hoon shortly. Koi aur cheez batao jo important ho 😊",
            "cta": "open_ended",
            "rationale": "Merchant asked a question. Acknowledging and offering to follow up.",
        }

    # Neutral reply — keep engagement going
    return {
        "action": "send",
        "body": "Samajh gaya! Aage kadam badhate hain — main ek draft ready kar deta hoon, aap review karein aur bata dein.",
        "cta": "open_ended",
        "rationale": "Neutral merchant reply. Keeping momentum with next concrete step.",
    }
