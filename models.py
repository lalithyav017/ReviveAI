"""
ReviveAI - Data access layer
-----------------------------
Thin, dependency-free helpers around the SQLite tables defined in
database.py. Every function opens its own short-lived connection so the
Flask dev server (and the background scheduler thread) can share the
database safely.
"""

import time
import uuid
from datetime import datetime, timezone

from database import db_cursor


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------

def create_customer(name, email):
    customer_id = new_id("cust")
    with db_cursor() as cur:
        cur.execute(
            "INSERT INTO customers (id, name, email, created_at) VALUES (?, ?, ?, ?)",
            (customer_id, name, email, _now_iso()),
        )
    return customer_id


def get_customer(customer_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_customer_history(customer_id):
    """Return past transaction outcomes for a customer, used for scoring."""
    with db_cursor() as cur:
        cur.execute(
            "SELECT status FROM transactions WHERE customer_id = ?", (customer_id,)
        )
        rows = [dict(r) for r in cur.fetchall()]
    total = len(rows)
    recovered = len([r for r in rows if r["status"] == "recovered"])
    return {
        "total_events": total,
        "recovered": recovered,
        "recovery_rate": (recovered / total) if total else 0.0,
    }


# --------------------------------------------------------------------------
# Transactions
# --------------------------------------------------------------------------

def create_transaction(customer_id, product_name, amount, currency, event_type,
                        failure_reason, checkout_url=None):
    txn_id = new_id("txn")
    now = _now_iso()
    with db_cursor() as cur:
        cur.execute(
            """INSERT INTO transactions
               (id, customer_id, product_name, amount, currency, event_type,
                failure_reason, status, recovery_score, checkout_url,
                attempts_made, next_action_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, 0, ?, ?, ?)""",
            (txn_id, customer_id, product_name, amount, currency, event_type,
             failure_reason, checkout_url, time.time(), now, now),
        )
    return txn_id


def get_transaction(txn_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM transactions WHERE id = ?", (txn_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def list_transactions(status=None):
    query = """SELECT t.*, c.name AS customer_name, c.email AS customer_email
               FROM transactions t JOIN customers c ON t.customer_id = c.id"""
    params = ()
    if status:
        query += " WHERE t.status = ?"
        params = (status,)
    query += " ORDER BY t.created_at DESC"
    with db_cursor() as cur:
        cur.execute(query, params)
        return [dict(r) for r in cur.fetchall()]


def due_transactions(limit=25):
    """Transactions that are pending/in_progress and whose next action time has passed."""
    now = time.time()
    with db_cursor() as cur:
        cur.execute(
            """SELECT * FROM transactions
               WHERE status IN ('pending', 'in_progress')
                 AND next_action_at <= ?
               ORDER BY next_action_at ASC
               LIMIT ?""",
            (now, limit),
        )
        return [dict(r) for r in cur.fetchall()]


def update_transaction_after_attempt(txn_id, new_status, next_action_at,
                                      recovery_score, attempts_made):
    with db_cursor() as cur:
        cur.execute(
            """UPDATE transactions
               SET status = ?, next_action_at = ?, recovery_score = ?,
                   attempts_made = ?, updated_at = ?
               WHERE id = ?""",
            (new_status, next_action_at, recovery_score, attempts_made,
             _now_iso(), txn_id),
        )


def mark_recovered(txn_id):
    with db_cursor() as cur:
        cur.execute(
            """UPDATE transactions
               SET status = 'recovered', updated_at = ?, recovered_at = ?
               WHERE id = ?""",
            (_now_iso(), _now_iso(), txn_id),
        )


def mark_lost(txn_id):
    with db_cursor() as cur:
        cur.execute(
            "UPDATE transactions SET status = 'lost', updated_at = ? WHERE id = ?",
            (_now_iso(), txn_id),
        )


# --------------------------------------------------------------------------
# Recovery attempts (the AI-generated outreach log)
# --------------------------------------------------------------------------

def log_recovery_attempt(txn_id, attempt_number, channel, subject, message,
                          offer, generated_by):
    attempt_id = new_id("att")
    with db_cursor() as cur:
        cur.execute(
            """INSERT INTO recovery_attempts
               (id, transaction_id, attempt_number, channel, subject, message,
                offer, generated_by, sent_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (attempt_id, txn_id, attempt_number, channel, subject, message,
             offer, generated_by, _now_iso()),
        )
    return attempt_id


def list_attempts_for_transaction(txn_id):
    with db_cursor() as cur:
        cur.execute(
            """SELECT * FROM recovery_attempts WHERE transaction_id = ?
               ORDER BY attempt_number ASC""",
            (txn_id,),
        )
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------
# Aggregate stats for the dashboard
# --------------------------------------------------------------------------

def get_dashboard_stats():
    with db_cursor() as cur:
        cur.execute("SELECT status, amount FROM transactions")
        rows = [dict(r) for r in cur.fetchall()]

    total_events = len(rows)
    recovered_rows = [r for r in rows if r["status"] == "recovered"]
    lost_rows = [r for r in rows if r["status"] == "lost"]
    active_rows = [r for r in rows if r["status"] in ("pending", "in_progress")]

    at_risk_revenue = sum(r["amount"] for r in rows if r["status"] != "recovered")
    recovered_revenue = sum(r["amount"] for r in recovered_rows)
    recovery_rate = (len(recovered_rows) / total_events * 100) if total_events else 0.0

    return {
        "total_events": total_events,
        "recovered_count": len(recovered_rows),
        "lost_count": len(lost_rows),
        "active_count": len(active_rows),
        "at_risk_revenue": round(at_risk_revenue, 2),
        "recovered_revenue": round(recovered_revenue, 2),
        "recovery_rate": round(recovery_rate, 1),
    }
