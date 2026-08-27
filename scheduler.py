"""
ReviveAI - Background Recovery Scheduler
------------------------------------------
A minimal, dependency-free scheduler built on Python's stdlib `threading`
module (no APScheduler / Celery / Redis required). Every
SCHEDULER_INTERVAL_SECONDS it scans the database for transactions whose
next follow-up is due and runs the AI recovery agent on them.
"""

import threading
import time

import models
import ai_agent
from config import config
from email_service import send_email


class RecoveryScheduler:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    def start(self):
        if self._thread and self._thread.is_alive():
            return  # already running
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        print(f"[ReviveAI] Recovery scheduler started "
              f"(checking every {config.SCHEDULER_INTERVAL_SECONDS}s).")

    def stop(self):
        self._stop_event.set()

    def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                process_due_transactions()
            except Exception as exc:
                # A scheduler tick must never crash the whole app.
                print(f"[ReviveAI] Scheduler tick error (ignored): {exc}")
            self._stop_event.wait(config.SCHEDULER_INTERVAL_SECONDS)


def process_due_transactions():
    due = models.due_transactions()
    for txn in due:
        process_single_transaction(txn)


def process_single_transaction(txn):
    """Run one recovery cycle for a single transaction and persist the result."""
    customer = models.get_customer(txn["customer_id"])
    if not customer:
        return

    attempt_number = txn["attempts_made"] + 1
    history = models.get_customer_history(txn["customer_id"])
    result = ai_agent.run_recovery_cycle(txn, customer, history, attempt_number)

    send_email(customer["email"], result["subject"], result["body"])

    models.log_recovery_attempt(
        txn_id=txn["id"],
        attempt_number=attempt_number,
        channel=result["strategy"]["channel"],
        subject=result["subject"],
        message=result["body"],
        offer=result["strategy"]["offer"],
        generated_by=result["generated_by"],
    )

    if attempt_number >= config.MAX_RECOVERY_ATTEMPTS:
        models.mark_lost(txn["id"])
    else:
        cadence = config.RECOVERY_CADENCE_SECONDS
        delay = cadence[min(attempt_number, len(cadence) - 1)]
        next_action_at = time.time() + delay
        models.update_transaction_after_attempt(
            txn_id=txn["id"],
            new_status="in_progress",
            next_action_at=next_action_at,
            recovery_score=result["score"],
            attempts_made=attempt_number,
        )


scheduler = RecoveryScheduler()
