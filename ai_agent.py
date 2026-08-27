"""
ReviveAI - Recovery Agent (the "AI" brain)
--------------------------------------------
This module decides, for every failed payment / abandoned checkout:

    1. WHY it likely happened          -> classify_failure_reason()
    2. HOW LIKELY it is to be recovered -> score_recovery_likelihood()
    3. WHAT to do about it              -> decide_strategy()
    4. WHAT to say to the customer      -> generate_message()

If an OPENAI_API_KEY is configured, generate_message() will call OpenAI to
write a fully personalized email. If not (or if the call fails for any
reason - network, quota, bad key, missing package, etc.) it automatically
and silently falls back to a polished rule-based template generator, so
ReviveAI **never** crashes or blocks on the AI step.
"""

import random
from config import config

# ---------------------------------------------------------------------------
# 1. Failure classification
# ---------------------------------------------------------------------------

FAILURE_REASON_WEIGHTS = {
    # payment_failed reasons -> base recoverability (0-1, higher = easier to win back)
    "insufficient_funds": 0.55,
    "card_declined": 0.60,
    "expired_card": 0.80,
    "bank_error": 0.70,
    "network_issue": 0.85,
    "incorrect_cvv": 0.75,
    # cart_abandoned reasons
    "price_hesitation": 0.45,
    "shipping_cost_concern": 0.65,
    "distracted_no_reason": 0.50,
    "comparison_shopping": 0.35,
}

DEFAULT_REASON_BY_EVENT = {
    "payment_failed": "card_declined",
    "cart_abandoned": "distracted_no_reason",
}


def classify_failure_reason(event_type, raw_reason):
    """Normalize a free-text / gateway reason code into a known bucket."""
    if raw_reason:
        key = raw_reason.strip().lower().replace(" ", "_")
        if key in FAILURE_REASON_WEIGHTS:
            return key
    return DEFAULT_REASON_BY_EVENT.get(event_type, "distracted_no_reason")


# ---------------------------------------------------------------------------
# 2. Recovery scoring
# ---------------------------------------------------------------------------

def score_recovery_likelihood(transaction, customer_history, attempt_number=1):
    """
    Returns a 0-100 recovery-likelihood score using a transparent, weighted
    heuristic model (amount tier, failure-reason recoverability, customer
    loyalty/history, and attempt-decay).
    """
    reason = classify_failure_reason(transaction["event_type"], transaction["failure_reason"])
    reason_weight = FAILURE_REASON_WEIGHTS.get(reason, 0.5)

    # Smaller baskets are statistically easier to win back than large ones.
    amount = float(transaction["amount"])
    if amount <= 25:
        amount_weight = 0.9
    elif amount <= 100:
        amount_weight = 0.75
    elif amount <= 300:
        amount_weight = 0.6
    else:
        amount_weight = 0.45

    # Returning / previously-recovered customers respond better.
    loyalty_weight = 0.5 + min(customer_history.get("recovery_rate", 0.0), 1.0) * 0.5
    if customer_history.get("total_events", 0) == 0:
        loyalty_weight = 0.55  # neutral prior for a brand-new customer

    # Each follow-up attempt has diminishing returns.
    decay = max(0.0, 1 - (attempt_number - 1) * 0.22)

    raw_score = (reason_weight * 0.4 + amount_weight * 0.3 + loyalty_weight * 0.3) * decay
    score = round(raw_score * 100, 1)
    return max(1.0, min(score, 99.0))


# ---------------------------------------------------------------------------
# 3. Strategy decision
# ---------------------------------------------------------------------------

def decide_strategy(transaction, score, attempt_number):
    """Pick a channel, incentive, and tone based on the score and attempt #."""
    reason = classify_failure_reason(transaction["event_type"], transaction["failure_reason"])

    if attempt_number == 1:
        tone = "helpful"
        offer = None
    elif attempt_number == 2:
        tone = "reassuring"
        offer = "10% off your order" if score < 70 else "Free shipping"
    else:
        tone = "urgent"
        offer = "15% off - final reminder" if reason in (
            "price_hesitation", "comparison_shopping", "shipping_cost_concern"
        ) else "We'll retry your card automatically in 24h"

    channel = "email"  # extensible: could route high-value/urgent cases to SMS
    return {"tone": tone, "offer": offer, "channel": channel, "reason": reason}


# ---------------------------------------------------------------------------
# 4. Message generation
# ---------------------------------------------------------------------------

REASON_COPY = {
    "insufficient_funds": "it looks like your card couldn't be charged at that moment",
    "card_declined": "your bank declined the charge",
    "expired_card": "the card on file appears to have expired",
    "bank_error": "your bank flagged a temporary issue while processing the charge",
    "network_issue": "a brief connection issue interrupted the payment",
    "incorrect_cvv": "the security code entered didn't match your card",
    "price_hesitation": "you were checking out but didn't complete your order",
    "shipping_cost_concern": "you left your cart right before checkout",
    "distracted_no_reason": "you got interrupted while checking out",
    "comparison_shopping": "you left some great items in your cart",
}

SUBJECT_TEMPLATES = {
    "helpful": [
        "{name}, quick fix for your order at {product}",
        "Almost there, {name} - let's finish your order",
    ],
    "reassuring": [
        "{name}, here's {offer} to complete your order",
        "We saved your cart, {name} - plus a little something extra",
    ],
    "urgent": [
        "{name}, your cart expires soon",
        "Last chance, {name}: {offer}",
    ],
}


def _rule_based_message(customer, transaction, strategy):
    """Deterministic, dependency-free template generator (the safe fallback)."""
    name = (customer.get("name") or "there").split(" ")[0]
    product = transaction.get("product_name") or "your order"
    reason_copy = REASON_COPY.get(strategy["reason"], "something interrupted your order")
    offer = strategy["offer"]

    subject_template = random.choice(SUBJECT_TEMPLATES[strategy["tone"]])
    subject = subject_template.format(name=name, product=product, offer=offer or "a special offer")

    lines = [f"Hi {name},", ""]
    if transaction["event_type"] == "payment_failed":
        lines.append(f"We noticed {reason_copy} while processing your payment for {product}.")
    else:
        lines.append(f"We noticed {reason_copy} for {product} - it's still saved and ready for you.")
    lines.append("")

    if strategy["tone"] == "helpful":
        lines.append("No worries at all - these things happen! You can pick up right where you left off:")
    elif strategy["tone"] == "reassuring":
        lines.append(f"To make it easier, here's {offer} when you complete your order today:")
    else:
        lines.append(f"Your items are only being held for a little longer. {offer or ''}".strip())

    lines.append("")
    lines.append(f"Complete your order: {transaction.get('checkout_url') or '[secure checkout link]'}")
    lines.append("")
    lines.append("If you've already sorted this out, feel free to ignore this message.")
    lines.append("")
    lines.append(f"- {config.SENDER_NAME}")

    body = "\n".join(lines)
    return subject, body


def _ai_generated_message(customer, transaction, strategy):
    """
    Attempts to use OpenAI to write a personalized email. Any failure
    (missing package, missing/invalid key, network error, rate limit, etc.)
    is caught and signaled to the caller, which then falls back safely.
    """
    if not config.USE_AI_GENERATION:
        return None

    try:
        from openai import OpenAI  # imported lazily so the package is optional

        client = OpenAI(api_key=config.OPENAI_API_KEY)
        name = (customer.get("name") or "there").split(" ")[0]

        prompt = (
            f"Write a short, friendly recovery email (under 120 words) for an "
            f"e-commerce customer named {name}. Event: {transaction['event_type']}. "
            f"Product: {transaction.get('product_name')}. Reason: {strategy['reason']}. "
            f"Tone: {strategy['tone']}. Incentive to mention: {strategy['offer'] or 'none'}. "
            f"Checkout link to include verbatim: {transaction.get('checkout_url') or '[checkout link]'}. "
            f"Sign off as '{config.SENDER_NAME}'. "
            f"Respond ONLY as: SUBJECT: <subject line>\\nBODY: <email body>"
        )

        response = client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
            timeout=15,
        )
        text = response.choices[0].message.content.strip()

        subject, body = None, None
        if "SUBJECT:" in text and "BODY:" in text:
            subject = text.split("SUBJECT:", 1)[1].split("BODY:", 1)[0].strip()
            body = text.split("BODY:", 1)[1].strip()

        if subject and body:
            return subject, body
        return None  # unexpected format -> fall back

    except Exception:
        # Deliberately broad: any AI/network/config failure silently falls
        # back to the rule-based generator so the recovery flow never breaks.
        return None


def generate_message(customer, transaction, strategy):
    """
    Returns (subject, body, generated_by) where generated_by is
    'openai' or 'rule_based'.
    """
    ai_result = _ai_generated_message(customer, transaction, strategy)
    if ai_result:
        subject, body = ai_result
        return subject, body, "openai"

    subject, body = _rule_based_message(customer, transaction, strategy)
    return subject, body, "rule_based"


# ---------------------------------------------------------------------------
# Orchestration entry point used by the scheduler / manual trigger
# ---------------------------------------------------------------------------

def run_recovery_cycle(transaction, customer, customer_history, attempt_number):
    """Run the full pipeline for a single transaction and return everything
    the caller needs to persist and send."""
    score = score_recovery_likelihood(transaction, customer_history, attempt_number)
    strategy = decide_strategy(transaction, score, attempt_number)
    subject, body, generated_by = generate_message(customer, transaction, strategy)
    return {
        "score": score,
        "strategy": strategy,
        "subject": subject,
        "body": body,
        "generated_by": generated_by,
    }
