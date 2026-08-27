"""
ReviveAI - Demo data seeder
-----------------------------
Populates the database with realistic sample customers and failed
payments / abandoned checkouts, so the dashboard has something to show
immediately after setup. Uses only Python's stdlib `random` module.

Run directly:
    python seed_data.py
"""

import random
import time

import database
import models

FIRST_NAMES = ["Ava", "Liam", "Maya", "Noah", "Zoe", "Ethan", "Priya", "Omar",
               "Isla", "Kai", "Chloe", "Diego", "Nina", "Ravi", "Sofia", "Leo"]
LAST_NAMES = ["Patel", "Nguyen", "Garcia", "Smith", "Kim", "Rossi", "Müller",
              "Johnson", "Silva", "Khan", "Dubois", "Chen", "Fernandes", "Brown"]

PRODUCTS = ["Wireless Earbuds Pro", "Minimalist Desk Lamp", "Running Shoes X2",
            "Organic Coffee Bundle", "Yoga Mat Deluxe", "Smart Water Bottle",
            "Leather Weekender Bag", "4K Webcam", "Ceramic Cookware Set",
            "Noise-Cancelling Headphones"]

PAYMENT_FAILURE_REASONS = ["card_declined", "insufficient_funds", "expired_card",
                            "bank_error", "network_issue", "incorrect_cvv"]
ABANDONED_REASONS = ["price_hesitation", "shipping_cost_concern",
                      "distracted_no_reason", "comparison_shopping"]


def random_email(name):
    handle = name.lower().replace(" ", ".")
    domain = random.choice(["example.com", "mail.com", "inbox.dev", "shopmail.io"])
    return f"{handle}{random.randint(1, 999)}@{domain}"


def seed(num_customers=14, num_events=22):
    database.init_db()

    customer_ids = []
    for _ in range(num_customers):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        customer_ids.append(models.create_customer(name, random_email(name)))

    for _ in range(num_events):
        customer_id = random.choice(customer_ids)
        event_type = random.choice(["payment_failed", "cart_abandoned"])
        reason = random.choice(
            PAYMENT_FAILURE_REASONS if event_type == "payment_failed" else ABANDONED_REASONS
        )
        product = random.choice(PRODUCTS)
        amount = round(random.uniform(15, 450), 2)
        txn_id = models.create_transaction(
            customer_id=customer_id,
            product_name=product,
            amount=amount,
            currency="USD",
            event_type=event_type,
            failure_reason=reason,
            checkout_url=f"https://shop.example.com/checkout/{txn_id_placeholder()}",
        )
        # Stagger next_action_at slightly so the scheduler doesn't fire all at once
        with database.db_cursor() as cur:
            cur.execute(
                "UPDATE transactions SET next_action_at = ? WHERE id = ?",
                (time.time() + random.uniform(1, 8), txn_id),
            )

    print(f"[ReviveAI] Seeded {num_customers} customers and {num_events} "
          f"failed/abandoned events.")


def txn_id_placeholder():
    # Just used to make demo checkout URLs look plausible before the real id exists.
    return models.new_id("chk")


if __name__ == "__main__":
    seed()
