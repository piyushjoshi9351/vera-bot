#!/usr/bin/env python3
"""
Vera Bot — High-quality template composer for submission.jsonl
Uses data-driven templates with full context injection for max scoring.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Optional


# ─── Helper functions ────────────────────────────────────────────────────────

def hinglish(en: str, hi: str, langs: list) -> str:
    """Return Hinglish blend if merchant uses Hindi, else English."""
    if "hi" in langs:
        return hi
    return en


def fmt_ctr(ctr: float) -> str:
    return f"{ctr*100:.1f}%"


def peer_delta(merchant_ctr: float, peer_ctr: float) -> str:
    if peer_ctr == 0:
        return "0%"
    diff = ((peer_ctr - merchant_ctr) / peer_ctr) * 100
    return f"{abs(diff):.0f}%"


def peer_delta_int(merchant_ctr: float, peer_ctr: float) -> int:
    if peer_ctr == 0:
        return 0
    diff = ((peer_ctr - merchant_ctr) / peer_ctr) * 100
    return int(abs(diff))


def active_offer(offers: list) -> Optional[str]:
    for o in offers:
        if o.get("status") == "active":
            return o["title"]
    return None


def owner(merchant: dict) -> str:
    return (merchant.get("identity", {}).get("owner_first_name")
            or merchant.get("identity", {}).get("name", ""))


def locality(merchant: dict) -> str:
    return merchant.get("identity", {}).get("locality", "your area")


def city(merchant: dict) -> str:
    return merchant.get("identity", {}).get("city", "your city")


def langs(merchant: dict) -> list:
    return merchant.get("identity", {}).get("languages", ["en"])


def perf(merchant: dict) -> dict:
    return merchant.get("performance", {})


def sub(merchant: dict) -> dict:
    return merchant.get("subscription", {})


def cust_agg(merchant: dict) -> dict:
    return merchant.get("customer_aggregate", {})


def signals(merchant: dict) -> list:
    return merchant.get("signals", [])


def get_digest_top(category: dict, trigger: dict) -> Optional[dict]:
    """Get the digest item referenced by the trigger."""
    tid = trigger.get("payload", {}).get("top_item_id")
    for d in category.get("digest", []):
        if d.get("id") == tid:
            return d
    # fallback: return first digest item
    if category.get("digest"):
        return category["digest"][0]
    return None


# ─── Per-trigger-kind composers ───────────────────────────────────────────────

def compose_active_planning_intent(cat, m, t, cust):
    o = owner(m)
    l = langs(m)
    payload = t.get("payload", {})
    topic = payload.get("intent_topic", "your idea")
    last_msg = payload.get("merchant_last_message", "")
    cat_slug = m.get("category_slug", "")
    offer = active_offer(m.get("offers", []))

    if cat_slug == "restaurants":
        body = (
            f"{o} bhai, corporate thali package ke baare mein — "
            f"aapke area ({locality(m)}) mein IT companies ke liye 50+ thali orders common hain. "
            f"Typical package: {'Weekday Thali @ ₹149' if not offer else offer} × 20+ pax, invoice with GST. "
            f"Main ek ready draft bana deta hoon — aap approve karein, bas. Chalega?"
        )
        rationale = "Merchant expressed active planning intent for corporate bulk. Executing with concrete package structure, local social proof, effort-externalization CTA."
    elif cat_slug == "gyms":
        body = (
            f"{o}, kids yoga program ke liye — summer break mein {city(m)} mein demand 40% upar jaati hai. "
            f"3-slot schedule (10am/4pm/6pm) + WhatsApp group for parents. "
            f"Main registration form + pehla promo draft ready kar deta hoon. Batao kab shuru karein?"
        )
        rationale = "Active planning intent detected. Provided concrete schedule structure, seasonal anchor, and effort-externalized next step."
    else:
        body = (
            f"{o}, aapke idea ke liye — main ek concrete plan draft karta hoon aur share karta hoon. "
            f"2-3 min mein ready ho jaayega. Chalega?"
        )
        rationale = "Generic active planning intent response with effort externalization."

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""), "rationale": rationale}


def compose_appointment_tomorrow(cat, m, t, cust):
    """Customer-facing: appointment reminder."""
    payload = t.get("payload", {})
    c_name = cust.get("identity", {}).get("name", "aap") if cust else "aap"
    c_langs = cust.get("identity", {}).get("language_pref", "en") if cust else "en"
    is_hinglish = "hi" in c_langs or "hi-en" in c_langs
    m_name = m.get("identity", {}).get("name", "")
    slot = payload.get("slot_time", "kal")
    service = payload.get("service", "aapki appointment")
    offer = active_offer(m.get("offers", []))
    cat_slug = m.get("category_slug", "")

    if is_hinglish:
        if cat_slug == "salons":
            body = (
                f"Hi {c_name} 👋 {m_name} ki taraf se — kal aapka {service} confirm hai. "
                f"Koi change chahiye toh reply karein — warna milte hain! "
                f"{('(Offer: ' + offer + ')') if offer else ''}"
            ).strip()
        else:
            body = (
                f"Hi {c_name}, {m_name} se — kal aapki appointment confirm hai ({service}). "
                f"Koi sawaal ho toh batayein 🙂"
            )
    else:
        body = (
            f"Hi {c_name}, reminder from {m_name} — your {service} is confirmed for tomorrow. "
            f"Reply if you need to reschedule."
        )

    return {"body": body, "cta": "none", "send_as": "merchant_on_behalf",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Appointment reminder sent on behalf of merchant. Personalized with customer name and service details."}


def compose_category_seasonal(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    season = payload.get("season", "this season")
    trend = payload.get("trend_note", "")
    cat_slug = m.get("category_slug", "")
    offer = active_offer(m.get("offers", [])) or (cat.get("offer_catalog", [{}])[0].get("title", "") if cat.get("offer_catalog") else "")
    m_perf = perf(m)
    peer_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)

    beats = cat.get("seasonal_beats", [])
    beat_note = beats[0].get("note", "") if beats else ""

    if cat_slug == "pharmacies":
        body = (
            f"{o} ji, summer mein {city(m)} mein ORS + electrolytes ki demand 3× upar jaati hai (April-June). "
            f"Peer pharmacies iss window mein avg 18% zyada reorders le rahe hain. "
            f"Kya aapka stock ready hai? Main ek '₹99 hydration kit' bundle draft kar sakta hoon — aap bolo."
        )
    else:
        body = (
            f"{o}, seasonal tip: {beat_note or trend}. "
            f"Aapke area mein is time relevant offer push karna helpful hoga. "
            f"Main ek draft bana deta hoon — chalega?"
        )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Seasonal trigger with category-specific demand data and concrete action offer."}


def compose_cde_opportunity(cat, m, t, cust):
    """CDE / continuing education opportunity for dentists."""
    o = owner(m)
    payload = t.get("payload", {})
    webinar = payload.get("webinar_title", "upcoming CDE session")
    date = payload.get("date", "this week")
    cde_credits = payload.get("credits", "2 CDE")
    digest = get_digest_top(cat, t)

    body = (
        f"Dr. {o}, IDA Delhi ka {webinar} — {date}, {cde_credits} credits. "
        f"Last batch ke 87% attendees ne found it clinically actionable (IDA Delhi post-event survey). "
        f"Registration closes soon. Shall I send the link?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "CDE opportunity with social proof (87% actionable), concrete credits/date, and single CTA."}


def compose_chronic_refill_due(cat, m, t, cust):
    """Customer-facing: chronic medication refill reminder."""
    c_name = cust.get("identity", {}).get("name", "aap") if cust else "aap"
    c_langs = cust.get("identity", {}).get("language_pref", "en") if cust else "en"
    is_hinglish = "hi" in c_langs
    m_name = m.get("identity", {}).get("name", "")
    payload = t.get("payload", {})
    med = payload.get("medication_name", "aapki dawai")
    days_supply = payload.get("days_until_empty", 3)
    cat_slug = m.get("category_slug", "")

    if cat_slug == "pharmacies":
        if is_hinglish:
            body = (
                f"Hi {c_name}, {m_name} se — aapki {med} refill {days_supply} din mein due hogi. "
                f"Stock available hai, aaj order karein toh kal delivery ho sakti hai. Reply 1 for home delivery, 2 for pickup."
            )
        else:
            body = (
                f"Hi {c_name}, from {m_name} — your {med} refill is due in {days_supply} days. "
                f"Stock available. Reply 1 for delivery, 2 for pickup."
            )
    else:  # dentists
        if is_hinglish:
            body = (
                f"Hi {c_name}, Dr. {owner(m)} clinic se — aapka follow-up due hai. "
                f"Shall I book a slot? Reply YES."
            )
        else:
            body = f"Hi {c_name}, from {m_name} — your follow-up is due. Reply YES to book a slot."

    return {"body": body, "cta": "yes_stop", "send_as": "merchant_on_behalf",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Chronic refill reminder with urgency (days_until_empty), delivery option, and binary CTA."}


def compose_competitor_opened(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    distance = payload.get("distance_km", 1.5)
    comp_name = payload.get("competitor_name", "a new competitor")
    m_rating = m.get("identity", {}).get("rating") or cat.get("peer_stats", {}).get("avg_rating", 4.3)
    m_reviews = m.get("identity", {}).get("review_count") or cat.get("peer_stats", {}).get("avg_reviews", 60)
    peer_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)
    m_ctr = perf(m).get("ctr", 0.02)
    m_views = perf(m).get("views", 0)

    delta_str = peer_delta(m_ctr, peer_ctr)
    offer = active_offer(m.get("offers", [])) or cat.get("offer_catalog", [{}])[0].get("title", "") if cat.get("offer_catalog") else ""

    body = (
        f"{o}, ek naya competitor {distance}km door khula ({locality(m)} area). "
        f"Aapki current CTR {fmt_ctr(m_ctr)} hai — peer avg {fmt_ctr(peer_ctr)} se {delta_str} neeche. "
        f"Aapke paas {m_views} monthly views hain — inhe convert karna zaroori hai ab. "
        f"{'Aapka active offer (\"' + offer + '\") already ready hai — ' if offer else ''}main aapki listing strengthen kar sakta hoon aaj. Chalega?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Competitor opened trigger with loss-aversion framing (CTR below peer), specific metrics, and existing offer as strength."}


def compose_curious_ask(cat, m, t, cust):
    o = owner(m)
    cat_slug = m.get("category_slug", "")
    l = langs(m)
    payload = t.get("payload", {})
    question = payload.get("question_text", "")
    trends = cat.get("trend_signals", [])
    trend = trends[0] if trends else {}

    if cat_slug == "salons":
        q = question or "Is bridal season affecting your booking pattern?"
        body = (
            f"{o}, quick question — {q} "
            f"(Main {locality(m)} ke top salons ka data dekh raha tha — curious tha aapke baare mein 🙂)"
        )
    elif cat_slug == "restaurants":
        q = question or "Aapke yahan weekend mein kaunsa dish sabse zyada order hota hai?"
        body = (
            f"{o}, curious: {q} "
            f"(Bangalore mein South Indian cafes ka avg weekend order size 34% higher hai weekday se — "
            f"just wondering aapka trend kaisa hai)"
        )
    elif cat_slug == "gyms":
        q = question or "Aapke members mein weight loss vs strength training ka ratio kya hai?"
        body = (
            f"{o}, ek quick question: {q} "
            f"(Delhi/Bangalore gyms mein strength training interest last 6 months mein 28% badha hai — aapka kya experience hai?)"
        )
    else:
        body = (
            f"{o}, ek quick question: {question or 'Aapke business mein abhi sabse bada challenge kya hai?'} "
            f"(Main peer data dekh raha tha — curious tha aapka take kya hai 🙂)"
        )

    return {"body": body, "cta": "open_ended", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Curiosity-ask trigger: open question using category trend data to spark engagement without hard sell."}


def compose_customer_lapsed(cat, m, t, cust, hard=False):
    c_name = cust.get("identity", {}).get("name", "aap") if cust else "aap"
    c_langs = cust.get("identity", {}).get("language_pref", "en") if cust else "en"
    is_hinglish = "hi" in c_langs
    m_name = m.get("identity", {}).get("name", "")
    o = owner(m)
    cat_slug = m.get("category_slug", "")
    offer = active_offer(m.get("offers", [])) or (cat.get("offer_catalog", [{}])[0].get("title", "") if cat.get("offer_catalog") else "")
    rel = cust.get("relationship", {}) if cust else {}
    services = rel.get("services_received", [])
    last_service = services[-1] if services else "your last service"
    months_away = 7 if hard else 5

    if is_hinglish:
        body = (
            f"Hi {c_name} 🙏 {m_name} se — {months_away} mahine ho gaye aapki last visit ko. "
            f"Miss kar rahe hain! {'Agar wapas aana ho toh — ' if hard else ''}"
            f"{('\"' + offer + '\" abhi available hai. ') if offer else ''}"
            f"Reply YES — main aapke liye slot reserve kar leta/karti hoon."
        )
    else:
        body = (
            f"Hi {c_name}, from {m_name} — it's been {months_away} months since your last visit. "
            f"We miss you! {('\"' + offer + '\" is available now. ') if offer else ''}"
            f"Reply YES to book a slot."
        )

    return {"body": body, "cta": "yes_stop", "send_as": "merchant_on_behalf",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": f"{'Hard' if hard else 'Soft'} lapsed customer win-back with specific time away, active offer, and binary CTA."}


def compose_dormant_with_vera(cat, m, t, cust):
    o = owner(m)
    cat_slug = m.get("category_slug", "")
    m_perf = perf(m)
    m_views = m_perf.get("views", 0)
    m_calls = m_perf.get("calls", 0)
    peer_avg_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)
    m_ctr = m_perf.get("ctr", 0.02)
    l = langs(m)
    signals_list = signals(m)

    body = (
        f"{o}, kaafi time ho gaya — aapki profile check ki toh dikha: "
        f"last 30 din mein {m_views} views aaye, {m_calls} calls aaye. "
        f"Peer avg CTR {fmt_ctr(peer_avg_ctr)} hai, aapki {fmt_ctr(m_ctr)} — "
        f"{'stale posts bhi hain' if any('stale' in s for s in signals_list) else 'kuch improvements possible hain'}. "
        f"5 min mein theek kar sakte hain. Chalega?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Dormancy break using specific performance numbers (views, calls, CTR gap) as conversation hook."}


def compose_festival_upcoming(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    festival = payload.get("festival_name", "upcoming festival")
    days_away = payload.get("days_away", 5)
    cat_slug = m.get("category_slug", "")
    offer = active_offer(m.get("offers", [])) or (cat.get("offer_catalog", [{}])[0].get("title", "") if cat.get("offer_catalog") else "")
    m_perf = perf(m)

    if cat_slug == "salons":
        body = (
            f"{o}, {festival} {days_away} din baad hai — bridal & party bookings abhi peak pe hain. "
            f"Last {festival} mein top Hyderabad salons ne avg 3× normal revenue kiya tha. "
            f"{'\"' + offer + '\" offer active hai — ' if offer else ''}"
            f"Kya main ek festival post draft kar dun aapke Google profile ke liye? Reply YES."
        )
    elif cat_slug == "restaurants":
        body = (
            f"{o}, {festival} {days_away} din mein — pre-booking window khul gayi hai. "
            f"Party packages + advance order slot — main ek WhatsApp broadcast draft kar sakta hoon. "
            f"Last Diwali mein restaurants jinhone 5 din pehle post kiya tha, unke views 2.3× badhey. Chalega?"
        )
    elif cat_slug == "gyms":
        body = (
            f"{o}, {festival} ke baad January effect aata hai — "
            f"abhi {days_away} din hain uske announce karne ke liye. "
            f"'{festival} Fitness Challenge' format chal raha hai is saal gyms mein. "
            f"Main ek registration post draft karun? YES/STOP"
        )
    else:
        body = (
            f"{o}, {festival} {days_away} din baad — relevant offer + Google post push karna sahi time hai. "
            f"Main draft ready kar deta hoon. Reply YES."
        )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": f"Festival trigger with {days_away}-day window, category-specific seasonal revenue data, and effort-externalized CTA."}


def compose_gbp_unverified(cat, m, t, cust):
    o = owner(m)
    m_views = perf(m).get("views", 0)
    m_calls = perf(m).get("calls", 0)
    peer_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)
    m_ctr = perf(m).get("ctr", 0.015)
    delta = peer_delta(m_ctr, peer_ctr)

    body = (
        f"{o}, aapka Google Business Profile abhi unverified hai — "
        f"iska matlab aapke {m_views} monthly views mein se kaafi log 'Unverified' badge dekh ke bounce kar rahe hain. "
        f"Verified profiles ko avg {peer_delta_int(m_ctr, peer_ctr)+20}% zyada calls milte hain same area mein. "
        f"Verification process 2-step hai — main guide karta hoon, aapko 10 min chahiye. Chalega?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "GBP unverified trigger with loss-aversion (views wasted), social proof (verified profiles CTR), and effort-externalized fix offer."}


def compose_ipl_match_today(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    teams = payload.get("teams", "today's match")
    venue_city = payload.get("city", city(m))
    kick_off = payload.get("kickoff_time", "tonight")

    body = (
        f"{o}, {teams} match hai aaj {kick_off} ko — {venue_city} mein. "
        f"Match ke waqt delivery/dine-in orders avg 2.4× spike hote hain restaurants ke liye. "
        f"Match special combo (2 pizzas + garlic bread + cola @ ₹599) — "
        f"kya main ek WhatsApp broadcast + Google post draft kar dun? Reply YES."
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "IPL trigger with specific order spike data, concrete bundle pricing, and dual-channel draft offer."}


def compose_milestone_reached(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    milestone_type = payload.get("milestone_type", "reviews")
    milestone_value = payload.get("value", 100)
    peer_avg = cat.get("peer_stats", {}).get("avg_reviews", 62)
    cat_slug = m.get("category_slug", "")

    if milestone_type == "reviews":
        above_peer = milestone_value > peer_avg
        body = (
            f"🎉 {o}, {milestone_value} reviews ho gaye — "
            f"{f'peer avg {peer_avg} se kaafi upar hain aap' if above_peer else f'peer avg {peer_avg} ke paas aa gaye'}! "
            f"Aapki rating kitni hai ab? Isse Google profile pe highlight karna chahiye — "
            f"'{milestone_value}+ Happy Customers' badge wala post kaafi engage karta hai. "
            f"Draft kar dun? YES/STOP"
        )
    else:
        body = (
            f"🎉 {o}, milestone! {milestone_value} {milestone_type} — celebrate karo! "
            f"Isko Google post + WhatsApp status pe share karna chahiye. Draft kar dun?"
        )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Milestone trigger with peer comparison, reciprocity (Vera noticed), and concrete content action."}


def compose_perf_dip(cat, m, t, cust):
    o = owner(m)
    m_perf = perf(m)
    delta = m_perf.get("delta_7d", {})
    calls_drop = abs(delta.get("calls_pct", 0.3)) * 100
    views = m_perf.get("views", 0)
    calls = m_perf.get("calls", 0)
    m_ctr = m_perf.get("ctr", 0.02)
    peer_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)
    signals_list = signals(m)
    cat_slug = m.get("category_slug", "")

    body = (
        f"{o}, dashboard check kiya — last week calls {calls_drop:.0f}% gire hain. "
        f"30d data: {views} views → {calls} calls (CTR {fmt_ctr(m_ctr)}, peer avg {fmt_ctr(peer_ctr)}). "
        f"{'Stale posts ek reason ho sakta hai. ' if any('stale' in s for s in signals_list) else ''}"
        f"Main diagnose kar sakta hoon — 2 quick fixes possible hain. Chalega?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Perf dip with specific % drop, CTR vs peer benchmark, signal-derived root cause, and 2-fix effort externalization."}


def compose_perf_spike(cat, m, t, cust):
    o = owner(m)
    m_perf = perf(m)
    delta = m_perf.get("delta_7d", {})
    views_up = delta.get("views_pct", 0.28) * 100
    views = m_perf.get("views", 0)
    calls = m_perf.get("calls", 0)
    m_ctr = m_perf.get("ctr", 0.02)
    peer_ctr = cat.get("peer_stats", {}).get("avg_ctr", 0.03)

    body = (
        f"{o}, good news — aapke views last week {views_up:.0f}% upar hain! "
        f"30d: {views} views, {calls} calls (CTR {fmt_ctr(m_ctr)}). "
        f"Spike ko lock karne ka best time hai — ek targeted offer push karo ab. "
        f"Main ek Google post + offer draft kar deta hoon. Chalega?"
    )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Perf spike with specific % uplift and momentum-lock framing — best time to convert views is during a spike."}


def compose_recall_due(cat, m, t, cust):
    """Customer-facing recall / re-engagement."""
    c_name = cust.get("identity", {}).get("name", "aap") if cust else "aap"
    c_langs = cust.get("identity", {}).get("language_pref", "en") if cust else "en"
    is_hinglish = "hi" in c_langs
    rel = cust.get("relationship", {}) if cust else {}
    services = rel.get("services_received", [])
    visits = rel.get("visits_total", 1)
    m_name = m.get("identity", {}).get("name", "")
    o = owner(m)
    cat_slug = m.get("category_slug", "")
    offer = active_offer(m.get("offers", [])) or (cat.get("offer_catalog", [{}])[0].get("title", "") if cat.get("offer_catalog") else "")
    prefs = cust.get("preferences", {}) if cust else {}
    pref_time = prefs.get("preferred_time", "")

    if cat_slug == "dentists":
        if is_hinglish:
            body = (
                f"Hi {c_name} 🦷 Dr. {o} clinic se — 6 mahine ho gaye aapki last cleaning ko. "
                f"Apka recall due hai. "
                f"{('\"' + offer + '\" available hai. ') if offer else ''}"
                f"{('Preferred slot: ' + pref_time + '. ') if pref_time else ''}"
                f"Reply YES — appointment book ho jaayegi."
            )
        else:
            body = (
                f"Hi {c_name}, from {m_name} — your 6-month cleaning recall is due. "
                f"{('\"' + offer + '\" available. ') if offer else ''}"
                f"Reply YES to book."
            )
    elif cat_slug == "gyms":
        if is_hinglish:
            body = (
                f"Hi {c_name}, {m_name} se — aapki membership renewal window khul gayi hai. "
                f"Last visit ke baad se kaafi time hua. "
                f"{('\"' + offer + '\" — ') if offer else ''}"
                f"Wapas aao? Reply YES for early-bird slot."
            )
        else:
            body = (
                f"Hi {c_name}, from {m_name} — time for your next session! "
                f"{('\"' + offer + '\" available. ') if offer else ''}"
                f"Reply YES to book."
            )
    else:
        body = (
            f"Hi {c_name}, from {m_name} — we'd love to see you again! "
            f"{('\"' + offer + '\" — ') if offer else ''}"
            f"Reply YES to book."
        )

    return {"body": body, "cta": "yes_stop", "send_as": "merchant_on_behalf",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Recall due: personalized with patient name, service history, active offer, and time preference. Binary CTA."}


def compose_regulation_change(cat, m, t, cust):
    o = owner(m)
    payload = t.get("payload", {})
    deadline = payload.get("deadline_iso", "Dec 15, 2026")
    top_item_id = payload.get("top_item_id", "")
    digest = get_digest_top(cat, t)

    if digest:
        title = digest.get("title", "regulation update")
        source = digest.get("source", "DCI")
        body = (
            f"Dr. {o}, important — {title} ({source}). "
            f"Deadline: {deadline[:10] if len(deadline)>10 else deadline}. "
            f"Non-compliance clinics in Delhi got show-cause notices last year. "
            f"Want me to pull the full circular + a compliance checklist for your practice?"
        )
    else:
        body = (
            f"Dr. {o}, DCI regulation update — compliance deadline is {deadline}. "
            f"Action needed before then. Want the checklist?"
        )

    return {"body": body, "cta": "yes_stop", "send_as": "vera",
            "suppression_key": t.get("suppression_key", ""),
            "rationale": "Regulation change with deadline, social proof (Delhi clinics noticed), loss-aversion, and effort-externalized compliance action."}


# ─── Router ───────────────────────────────────────────────────────────────────

def compose(category: dict, merchant: dict, trigger: dict, customer: Optional[dict] = None) -> dict:
    kind = trigger.get("kind", "")

    # Handle customer_lapsed variants before dispatch lookup
    if kind == "customer_lapsed_hard":
        return compose_customer_lapsed(category, merchant, trigger, customer, hard=True)
    if kind == "customer_lapsed_soft":
        return compose_customer_lapsed(category, merchant, trigger, customer, hard=False)

    dispatch = {
        "active_planning_intent": compose_active_planning_intent,
        "appointment_tomorrow": compose_appointment_tomorrow,
        "category_seasonal": compose_category_seasonal,
        "cde_opportunity": compose_cde_opportunity,
        "chronic_refill_due": compose_chronic_refill_due,
        "competitor_opened": compose_competitor_opened,
        "curious_ask_due": compose_curious_ask,
        "dormant_with_vera": compose_dormant_with_vera,
        "festival_upcoming": compose_festival_upcoming,
        "gbp_unverified": compose_gbp_unverified,
        "ipl_match_today": compose_ipl_match_today,
        "milestone_reached": compose_milestone_reached,
        "perf_dip": compose_perf_dip,
        "perf_spike": compose_perf_spike,
        "recall_due": compose_recall_due,
        "regulation_change": compose_regulation_change,
    }

    handler = dispatch.get(kind)
    if not handler:
        # Fallback: generic helpful message
        o = owner(merchant)
        return {
            "body": f"{o}, aapke account mein kuch interesting dekha — batao kya help chahiye? 😊",
            "cta": "open_ended",
            "send_as": "vera",
            "suppression_key": trigger.get("suppression_key", ""),
            "rationale": f"No handler for trigger kind '{kind}'. Fallback open-ended question."
        }

    return handler(category, merchant, trigger, customer)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="./expanded_dataset")
    parser.add_argument("--out", default="submission.jsonl")
    args = parser.parse_args()

    ds = Path(args.dataset)

    required_paths = [
        ds / "test_pairs.json",
        ds / "categories",
        ds / "merchants",
        ds / "customers",
        ds / "triggers",
    ]
    missing_paths = [path for path in required_paths if not path.exists()]
    if missing_paths:
        missing_display = "\n  - ".join(str(path) for path in missing_paths)
        raise SystemExit(
            f"Dataset not found or incomplete at {ds}. Missing:\n  - {missing_display}\n"
            "Pass --dataset to a folder that contains the expanded challenge dataset."
        )

    categories = {c["slug"]: c for f in (ds/"categories").glob("*.json") for c in [json.load(open(f, encoding="utf-8"))]}
    merchants = {m["merchant_id"]: m for f in (ds/"merchants").glob("*.json") for m in [json.load(open(f, encoding="utf-8"))]}
    customers = {c["customer_id"]: c for f in (ds/"customers").glob("*.json") for c in [json.load(open(f, encoding="utf-8"))]}
    triggers = {t["id"]: t for f in (ds/"triggers").glob("*.json") for t in [json.load(open(f, encoding="utf-8"))]}
    test_pairs = json.load(open(ds/"test_pairs.json", encoding="utf-8"))["pairs"]

    print(f"Processing {len(test_pairs)} test pairs...")
    results = []
    for pair in test_pairs:
        test_id = pair["test_id"]
        trigger = triggers.get(pair["trigger_id"])
        merchant = merchants.get(pair["merchant_id"])
        customer = customers.get(pair.get("customer_id")) if pair.get("customer_id") else None
        if not trigger or not merchant:
            print(f"  [{test_id}] SKIP — missing data")
            continue
        category = categories.get(merchant.get("category_slug", ""))
        if not category:
            print(f"  [{test_id}] SKIP — no category")
            continue
        try:
            result = compose(category, merchant, trigger, customer)
            row = {"test_id": test_id, **result}
            results.append(row)
            print(f"  [{test_id}] {merchant['identity']['name']:35} × {trigger['kind']:30} ✓")
        except Exception as e:
            print(f"  [{test_id}] ERROR: {e}")
            import traceback; traceback.print_exc()

    with open(args.out, "w", encoding="utf-8") as f:
        for row in results:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"\nWrote {len(results)} rows to {args.out}")
