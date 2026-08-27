# ReviveAI

**An AI-powered revenue recovery agent for failed payments and abandoned checkouts.**

ReviveAI watches for failed payments and abandoned checkouts, scores each one's
likelihood of recovery, and automatically writes and "sends" a personalized
win-back email on a follow-up cadence — all visible on a live dashboard.

It runs completely standalone: no external database server, no message
queue, and no API key required. If you add an OpenAI key later, it
automatically upgrades from rule-based emails to AI-generated ones.

---

## What it does

1. **Ingests events** — either simulated from the dashboard, or via two
   webhook endpoints your payment/checkout provider (Stripe, Shopify, etc.)
   could call in a real integration: `payment_failed` and `cart_abandoned`.
2. **Classifies the failure reason** (card declined, insufficient funds,
   price hesitation, shipping cost concern, etc.).
3. **Scores recovery likelihood** (0–100) using a transparent, weighted model
   based on order size, failure reason, and customer history.
4. **Decides a strategy** — tone, incentive (discount / free shipping /
   urgency), and channel — that escalates over up to 3 follow-up attempts.
5. **Generates a personalized message** — via OpenAI if configured, or a
   polished built-in template writer if not.
6. **Sends it** — simulated by default (printed to console + saved to
   `/logs/sent_emails`), or via real SMTP if you configure it.
7. **Tracks everything** on a dashboard: at-risk revenue, recovered revenue,
   recovery rate, and a per-transaction recovery timeline.

A background scheduler thread checks for due follow-ups every few seconds —
no Celery, Redis, or cron job required.

---

## Project structure

```
ReviveAI/
├── app.py              # Flask app: routes, dashboard, webhooks, manual controls
├── config.py           # All settings, loaded from .env (safe defaults included)
├── database.py         # SQLite schema + connection helper (stdlib sqlite3)
├── models.py           # Data access layer (customers, transactions, attempts)
├── ai_agent.py         # The recovery "brain": scoring, strategy, message writer
├── email_service.py    # Simulated / real email delivery
├── scheduler.py        # Background thread that runs due recoveries
├── seed_data.py        # Generates demo customers + failed/abandoned events
├── requirements.txt
├── .env.example        # Copy to .env to customize (optional)
├── templates/           # Jinja2 HTML (dashboard + transaction detail)
├── static/style.css     # Design system
├── data/                 # SQLite database file lives here (auto-created)
└── logs/sent_emails/     # Simulated emails land here (auto-created)
```

---

## Setup (VS Code / any machine)

**Requirements:** Python 3.9+

1. **Open the folder in VS Code**
   `File → Open Folder... → ReviveAI`

2. **Create a virtual environment** (recommended, in the VS Code terminal):

   ```bash
   python -m venv venv
   ```

   Activate it:
   - macOS/Linux: `source venv/bin/activate`
   - Windows: `venv\Scripts\activate`

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **(Optional) Configure environment variables:**

   ```bash
   cp .env.example .env
   ```

   You can leave `.env` untouched (or skip creating it entirely) and
   ReviveAI will run with safe defaults: simulated email, rule-based
   messages, and a local SQLite file.

5. **(Optional) Seed demo data** so the dashboard isn't empty on first run:

   ```bash
   python seed_data.py
   ```

6. **Run the app:**

   ```bash
   python app.py
   ```

7. Open **http://127.0.0.1:5000** in your browser.

That's it — the database, log folders, and scheduler all initialize
automatically on startup.

---

## Using the dashboard

- **Simulate an event** — click the button on the dashboard to fire a fake
  `payment_failed` or `cart_abandoned` webhook and watch ReviveAI pick it up.
- **Filter** transactions by status: pending, in progress, recovered, lost.
- **Open a transaction** to see its recovery score, the full email timeline,
  and manual controls: *Run recovery agent now*, *Mark recovered*, *Mark lost*.
- **Stats bar** shows at-risk revenue, recovered revenue, recovery rate, and
  active recoveries in real time.

By default the demo cadence is fast (5s / 30s / 90s between attempts) so you
can watch the full lifecycle in a couple of minutes. For a real deployment,
change `RECOVERY_CADENCE_SECONDS` in `.env` to real hours expressed in
seconds, e.g. `0,86400,259200` (immediate, 24h, 72h).

---

## Enabling real AI-generated emails (optional)

By default, `OPENAI_API_KEY` is empty and ReviveAI uses its built-in
rule-based message writer — which is fully functional and requires nothing
extra. To use OpenAI instead:

1. Add to `.env`:
   ```
   OPENAI_API_KEY=sk-...
   OPENAI_MODEL=gpt-4o-mini
   ```
2. Restart the app. The dashboard banner will confirm AI generation is live.
3. If the API call ever fails for any reason (bad key, no quota, network
   issue), ReviveAI automatically and silently falls back to the rule-based
   writer for that message — the recovery flow never breaks.

## Enabling real email delivery (optional)

Set in `.env`:

```
SMTP_ENABLED=True
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your-app-password
```

With `SMTP_ENABLED=False` (default), nothing is ever sent over the network —
messages are only printed to the console and saved under `logs/sent_emails/`.

---

## Connecting to a real payment provider

`POST /webhook/payment-failed` and `POST /webhook/cart-abandoned` accept
either form data or JSON with these fields:

```json
{
  "customer_name": "Jordan Lee",
  "customer_email": "jordan@example.com",
  "product_name": "Wireless Earbuds Pro",
  "amount": 89.00,
  "reason": "card_declined"
}
```

Point your payment gateway's webhook (e.g. Stripe's `payment_intent.payment_failed`,
or your storefront's abandoned-cart hook) at these endpoints, mapping their
payload fields to the ones above.

---

## Troubleshooting

- **Port already in use** — change `PORT` in `.env`, or stop the other process.
- **`ModuleNotFoundError`** — make sure your virtual environment is activated
  and you ran `pip install -r requirements.txt`.
- **Dashboard is empty** — run `python seed_data.py`, or use the "Simulate an
  event" panel on the dashboard.
- **Want a clean slate** — delete `data/reviveai.db` and restart; it will be
  recreated automatically.
