"""
Vera Bot HTTP Server
Exposes: POST /v1/context, POST /v1/tick, POST /v1/reply, GET /v1/healthz, GET /v1/metadata
"""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from threading import Lock
from typing import Optional

from flask import Flask, jsonify, request

from composer import compose
from reply_handler import respond

app = Flask(__name__)
start_time = time.time()

# ─── In-memory state store ────────────────────────────────────────────────────
_lock = Lock()

# Context stores keyed by context_id → {version, payload, scope}
_contexts: dict[str, dict] = {}  # all scopes merged here

# Active conversations: conv_id → {merchant_id, customer_id, category_slug, history, turn}
_conversations: dict[str, dict] = {}

# Track which triggers have been sent (suppression)
_sent_suppressions: set[str] = set()


def get_context(scope: str, context_id: str) -> Optional[dict]:
    key = f"{scope}:{context_id}"
    entry = _contexts.get(key)
    return entry["payload"] if entry else None


def get_merchant_category(merchant: dict) -> Optional[dict]:
    slug = merchant.get("category_slug")
    if not slug:
        return None
    return get_context("category", slug)


def build_health_payload() -> dict:
    with _lock:
        counts = {}
        for key in _contexts:
            scope = key.split(":")[0]
            counts[scope] = counts.get(scope, 0) + 1

    return {
        "status": "ok",
        "uptime_seconds": int(time.time() - start_time),
        "contexts_loaded": {
            "category": counts.get("category", 0),
            "merchant": counts.get("merchant", 0),
            "customer": counts.get("customer", 0),
            "trigger": counts.get("trigger", 0),
        },
    }


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.route("/v1/context", methods=["POST"])
def context_push():
    body = request.get_json(force=True)
    scope = body.get("scope")
    context_id = body.get("context_id")
    version = body.get("version", 1)
    payload = body.get("payload", {})
    delivered_at = body.get("delivered_at", datetime.now(timezone.utc).isoformat())

    valid_scopes = {"category", "merchant", "customer", "trigger"}
    if scope not in valid_scopes:
        return jsonify({"accepted": False, "reason": "invalid_scope", "details": f"scope must be one of {valid_scopes}"}), 400

    if not context_id:
        return jsonify({"accepted": False, "reason": "missing_context_id"}), 400

    key = f"{scope}:{context_id}"
    with _lock:
        existing = _contexts.get(key)
        if existing and existing["version"] > version:
            return jsonify({"accepted": False, "reason": "stale_version", "current_version": existing["version"]}), 409

        _contexts[key] = {
            "scope": scope,
            "context_id": context_id,
            "version": version,
            "payload": payload,
            "stored_at": datetime.now(timezone.utc).isoformat(),
        }

    ack_id = f"ack_{uuid.uuid4().hex[:8]}"
    return jsonify({
        "accepted": True,
        "ack_id": ack_id,
        "stored_at": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/v1/tick", methods=["POST"])
def tick():
    body = request.get_json(force=True)
    now_str = body.get("now", datetime.now(timezone.utc).isoformat())
    available_trigger_ids = body.get("available_triggers", [])

    actions = []

    with _lock:
        for trigger_id in available_trigger_ids:
            trigger = get_context("trigger", trigger_id)
            if not trigger:
                continue

            suppression_key = trigger.get("suppression_key", trigger_id)
            if suppression_key in _sent_suppressions:
                continue

            merchant_id = trigger.get("merchant_id") or trigger.get("payload", {}).get("merchant_id")
            if not merchant_id:
                continue

            merchant = get_context("merchant", merchant_id)
            if not merchant:
                continue

            category = get_merchant_category(merchant)
            if not category:
                continue

            customer_id = trigger.get("customer_id")
            customer = get_context("customer", customer_id) if customer_id else None

            try:
                result = compose(category, merchant, trigger, customer)
            except Exception as e:
                app.logger.error(f"compose error for {trigger_id}: {e}")
                continue

            conv_id = f"conv_{uuid.uuid4().hex[:8]}"
            m_languages = merchant.get("identity", {}).get("languages", ["en"])

            # Initialize conversation state
            _conversations[conv_id] = {
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "category_slug": merchant.get("category_slug", "unknown"),
                "history": [{"from": "vera", "body": result["body"], "ts": now_str}],
                "turn": 1,
                "trigger_id": trigger_id,
            }

            _sent_suppressions.add(suppression_key)

            # Build template params (first outbound = template required)
            m_name = merchant.get("identity", {}).get("owner_first_name") or merchant.get("identity", {}).get("name", "")
            template_params = [m_name, trigger.get("kind", "update"), result["body"][:50]]

            actions.append({
                "conversation_id": conv_id,
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "send_as": result.get("send_as", "vera"),
                "trigger_id": trigger_id,
                "template_name": "vera_outbound_v1",
                "template_params": template_params,
                "body": result["body"],
                "cta": result.get("cta", "open_ended"),
                "suppression_key": suppression_key,
                "rationale": result.get("rationale", ""),
            })

    return jsonify({"actions": actions})


@app.route("/v1/reply", methods=["POST"])
def reply():
    body = request.get_json(force=True)
    conv_id = body.get("conversation_id")
    merchant_id = body.get("merchant_id")
    customer_id = body.get("customer_id")
    from_role = body.get("from_role", "merchant")
    message = body.get("message", "")
    received_at = body.get("received_at", datetime.now(timezone.utc).isoformat())
    turn_number = body.get("turn_number", 2)

    with _lock:
        state = _conversations.get(conv_id)
        if not state:
            # Reconstruct minimal state if conversation not found
            merchant = get_context("merchant", merchant_id) if merchant_id else {}
            state = {
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "category_slug": (merchant or {}).get("category_slug", "unknown"),
                "history": [],
                "turn": turn_number,
            }

        # Add this incoming message to history
        state["history"].append({
            "from": from_role,
            "body": message,
            "ts": received_at,
        })
        state["turn"] = turn_number

    try:
        result = respond(state, message)
    except Exception as e:
        app.logger.error(f"respond error for {conv_id}: {e}")
        return jsonify({
            "action": "send",
            "body": "Ek second — main check karta/karti hoon aur wapas aata/aati hoon.",
            "cta": "none",
            "rationale": "Fallback response due to internal error.",
        })

    # Update history with bot's reply (if sending)
    if result.get("action") == "send":
        with _lock:
            if conv_id in _conversations:
                _conversations[conv_id]["history"].append({
                    "from": "vera",
                    "body": result.get("body", ""),
                    "ts": datetime.now(timezone.utc).isoformat(),
                })

    return jsonify(result)


@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
@app.route("/healthz", methods=["GET"])
@app.route("/v1/healthz", methods=["GET"])
def healthz():
    return jsonify(build_health_payload())


@app.route("/v1/metadata", methods=["GET"])
def metadata():
    return jsonify({
        "team_name": "Vera Challenger",
        "team_members": ["Participant"],
        "model": "claude-sonnet-4-20250514",
        "approach": "Claude-powered 4-context composer with trigger-aware routing, auto-reply detection, intent-handoff, and multi-turn conversation state management",
        "contact_email": "participant@example.com",
        "version": "1.0.0",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
