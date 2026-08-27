"""
ReviveAI - AI-Powered Revenue Recovery Agent
-----------------------------------------------
Entry point. Run with:

    python app.py

Then open http://127.0.0.1:5000 in your browser.
"""

from flask import Flask, render_template, request, redirect, url_for, jsonify

import database
import models
import ai_agent
from config import config
from scheduler import scheduler, process_single_transaction

app = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.route("/")
def dashboard():
    status_filter = request.args.get("status")
    transactions = models.list_transactions(status=status_filter)
    stats = models.get_dashboard_stats()
    return render_template(
        "dashboard.html",
        transactions=transactions,
        stats=stats,
        status_filter=status_filter,
        ai_enabled=config.USE_AI_GENERATION,
        max_attempts=config.MAX_RECOVERY_ATTEMPTS,
    )


@app.route("/transaction/<txn_id>")
def transaction_detail(txn_id):
    txn = models.get_transaction(txn_id)
    if not txn:
        return "Transaction not found", 404
    customer = models.get_customer(txn["customer_id"])
    attempts = models.list_attempts_for_transaction(txn_id)
    return render_template(
        "transaction_detail.html", txn=txn, customer=customer, attempts=attempts
    )


# ---------------------------------------------------------------------------
# Simulated inbound webhooks (stand-ins for Stripe / Shopify / your gateway)
# ---------------------------------------------------------------------------

@app.route("/webhook/payment-failed", methods=["POST"])
def webhook_payment_failed():
    return _create_event_from_form(request, "payment_failed")


@app.route("/webhook/cart-abandoned", methods=["POST"])
def webhook_cart_abandoned():
    return _create_event_from_form(request, "cart_abandoned")


def _create_event_from_form(req, event_type):
    data = req.form if req.form else (req.get_json(silent=True) or {})

    name = data.get("customer_name", "New Customer")
    email = data.get("customer_email", "customer@example.com")
    product_name = data.get("product_name", "Unnamed Product")
    amount = float(data.get("amount", 49.99) or 49.99)
    reason = data.get("reason", "")

    customer_id = models.create_customer(name, email)
    txn_id = models.create_transaction(
        customer_id=customer_id,
        product_name=product_name,
        amount=amount,
        currency="USD",
        event_type=event_type,
        failure_reason=reason,
        checkout_url=f"https://shop.example.com/checkout/{txn_id_stub()}",
    )

    if req.is_json:
        return jsonify({"status": "created", "transaction_id": txn_id}), 201
    return redirect(url_for("dashboard"))


def txn_id_stub():
    return models.new_id("chk")


# ---------------------------------------------------------------------------
# Manual controls (for demoing the agent without waiting on the scheduler)
# ---------------------------------------------------------------------------

@app.route("/recover/<txn_id>", methods=["POST"])
def trigger_recovery_now(txn_id):
    txn = models.get_transaction(txn_id)
    if not txn:
        return "Transaction not found", 404
    process_single_transaction(txn)
    return redirect(url_for("transaction_detail", txn_id=txn_id))


@app.route("/mark-recovered/<txn_id>", methods=["POST"])
def mark_recovered(txn_id):
    models.mark_recovered(txn_id)
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/mark-lost/<txn_id>", methods=["POST"])
def mark_lost(txn_id):
    models.mark_lost(txn_id)
    return redirect(request.referrer or url_for("dashboard"))


# ---------------------------------------------------------------------------
# JSON API (for the dashboard's live stats refresh / external integrations)
# ---------------------------------------------------------------------------

@app.route("/api/stats")
def api_stats():
    return jsonify(models.get_dashboard_stats())


@app.route("/api/transactions")
def api_transactions():
    return jsonify(models.list_transactions(status=request.args.get("status")))


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

def bootstrap():
    database.init_db()
    scheduler.start()


bootstrap()

if __name__ == "__main__":
    print(f"\n[ReviveAI] AI generation: "
          f"{'ENABLED (OpenAI)' if config.USE_AI_GENERATION else 'DISABLED - using rule-based fallback'}")
    print(f"[ReviveAI] Email mode: {'REAL SMTP' if config.SMTP_ENABLED else 'SIMULATED (console + /logs)'}")
    print(f"[ReviveAI] Dashboard: http://{config.HOST}:{config.PORT}\n")
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, use_reloader=False)
