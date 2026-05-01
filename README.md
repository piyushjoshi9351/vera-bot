# Vera Bot — magicpin AI Challenge Submission

## Approach

**Architecture**: Deterministic 4-context composer with trigger-kind routing, category-voice enforcement, and multi-turn conversation state management.

### Core design choices

**1. Trigger-kind routing over a monolithic prompt**
Each trigger kind (`perf_dip`, `competitor_opened`, `recall_due`, etc.) has a dedicated handler that knows exactly what data to surface and which compulsion levers to pull. This avoids the "generic helpful message" failure mode and ensures every message has a clear "why now."

**2. Specificity-first composition**
Every handler extracts verifiable numbers from context before composing — CTR vs peer median, actual view/call counts, exact days since last visit, named digest sources. The judge rubric rewards anchoring on verifiable facts, and we make this structural rather than incidental.

**3. Language-aware output**
Merchants with `"hi"` in their language list get Hinglish output. Customer-facing messages match the customer's `language_pref`. This is checked per-message, not once at startup.

**4. Auto-reply detection** (multi-turn)
Detects canned WhatsApp Business auto-replies via phrase matching. Tries once to break through, then exits gracefully — avoiding the 2-3 turn waste that production Vera suffers.

**5. Intent-handoff**
When a merchant says "yes / haan / go ahead / karo", the bot immediately executes and reports back rather than re-qualifying. Production Vera's biggest miss is routing back to pitching after explicit intent.

**6. Compulsion levers used per trigger**
- `perf_dip/spike`: specificity + loss-aversion / momentum-lock
- `competitor_opened`: loss-aversion + CTR gap vs peer
- `dormant_with_vera`: reciprocity (Vera noticed) + specific numbers
- `curious_ask_due`: curiosity + social proof (category trend data)
- `milestone_reached`: reciprocity + peer comparison + content action
- `recall_due / customer_lapsed`: name personalization + active offer + binary slot CTA
- `festival_upcoming`: social proof (last year's revenue data) + days-remaining urgency

### What tradeoffs I made

- **Template-based vs LLM-generated**: Templates are deterministic and faster (<1ms vs 3-5s per call), which matters at scale. The tradeoff is less linguistic variety — LLM would produce more natural variation. For the submission, templates are more reliable under the 30s timeout constraint.
- **Category-specific vs generic**: Deep handlers per category × trigger kind. The tradeoff is maintenance complexity, but scoring on "category fit" makes this worthwhile.

### What additional context would have helped most

1. **Real merchant reply corpus** — knowing how merchants actually word acceptance vs rejection would sharpen auto-reply detection and intent routing significantly.
2. **Seasonal timing for each city** — wedding season differs between Delhi (Nov-Feb) and Bangalore (Oct-Jan); a city-level calendar would improve festival/seasonal triggers.
3. **Offer performance data** — which offer types (service-at-price vs percentage discount) convert better in which categories would let us prioritize CTAs.
4. **WhatsApp template pre-approval list** — knowing which templates are pre-approved would prevent guessing at template structures for first outbound messages.

## File structure

```
bot.py / composer.py   — core compose() function + trigger handlers
server.py              — Flask HTTP server (5 endpoints)
reply_handler.py       — multi-turn respond() function
generate_submission.py — script to generate submission.jsonl
submission.jsonl        — 30 pre-generated test pair responses
```

## Running the server

```bash
pip install flask
python3 server.py  # starts on port 8080
```

Environment variable `PORT` overrides the default port.

## API summary

| Endpoint | Method | Purpose |
|---|---|---|
| `/v1/context` | POST | Receive context pushes (category/merchant/customer/trigger) |
| `/v1/tick` | POST | Periodic wake-up; bot decides what to send |
| `/v1/reply` | POST | Receive merchant/customer reply; bot responds |
| `/v1/healthz` | GET | Liveness probe |
| `/v1/metadata` | GET | Bot identity |
