"""Seed script for mocks/MySaaS.db — e-commerce SaaS schema with incident-relevant data."""
import sqlite3
import random
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "MySaaS.db"


def ts(days_ago: float, hours: float = 0) -> str:
    dt = datetime.utcnow() - timedelta(days=days_ago, hours=hours)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# ── Schema ────────────────────────────────────────────────────────────────────

cur.executescript("""
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS tenants (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    plan        TEXT NOT NULL CHECK(plan IN ('starter','growth','enterprise')),
    status      TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended','churned')),
    created_at  TEXT NOT NULL,
    region      TEXT NOT NULL DEFAULT 'us-east-1'
);

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
    email       TEXT NOT NULL UNIQUE,
    role        TEXT NOT NULL CHECK(role IN ('owner','admin','staff')),
    created_at  TEXT NOT NULL,
    last_login  TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
    sku         TEXT NOT NULL,
    title       TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock       INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','archived','draft')),
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY,
    tenant_id       INTEGER NOT NULL REFERENCES tenants(id),
    customer_email  TEXT NOT NULL,
    status          TEXT NOT NULL CHECK(status IN ('pending','paid','fulfilled','cancelled','refunded')),
    total_cents     INTEGER NOT NULL,
    currency        TEXT NOT NULL DEFAULT 'USD',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id              INTEGER PRIMARY KEY,
    order_id        INTEGER NOT NULL REFERENCES orders(id),
    gateway         TEXT NOT NULL CHECK(gateway IN ('stripe','paypal','mercadopago')),
    status          TEXT NOT NULL CHECK(status IN ('succeeded','failed','pending','refunded')),
    amount_cents    INTEGER NOT NULL,
    error_code      TEXT,
    error_message   TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    id              INTEGER PRIMARY KEY,
    tenant_id       INTEGER NOT NULL REFERENCES tenants(id),
    plan            TEXT NOT NULL,
    status          TEXT NOT NULL CHECK(status IN ('active','past_due','cancelled','trialing')),
    current_period_start TEXT NOT NULL,
    current_period_end   TEXT NOT NULL,
    mrr_cents       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS webhooks (
    id          INTEGER PRIMARY KEY,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
    event_type  TEXT NOT NULL,
    endpoint    TEXT NOT NULL,
    status      TEXT NOT NULL CHECK(status IN ('delivered','failed','pending')),
    http_status INTEGER,
    attempts    INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_logs (
    id              INTEGER PRIMARY KEY,
    tenant_id       INTEGER NOT NULL REFERENCES tenants(id),
    method          TEXT NOT NULL,
    path            TEXT NOT NULL,
    status_code     INTEGER NOT NULL,
    duration_ms     INTEGER NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS error_logs (
    id          INTEGER PRIMARY KEY,
    tenant_id   INTEGER REFERENCES tenants(id),
    service     TEXT NOT NULL,
    level       TEXT NOT NULL CHECK(level IN ('warning','error','critical')),
    message     TEXT NOT NULL,
    stack_trace TEXT,
    created_at  TEXT NOT NULL
);
""")

# ── Tenants ───────────────────────────────────────────────────────────────────

tenants = [
    (1, "Acme Store",       "enterprise", "active",    ts(400), "us-east-1"),
    (2, "FashionHub",       "growth",     "active",    ts(300), "us-east-1"),
    (3, "GadgetWorld",      "growth",     "active",    ts(200), "eu-west-1"),
    (4, "OrganicBasket",    "starter",    "active",    ts(150), "us-east-1"),
    (5, "TechGear Pro",     "enterprise", "active",    ts(500), "us-west-2"),
    (6, "BeautyBliss",      "starter",    "suspended", ts(100), "us-east-1"),
]
cur.executemany(
    "INSERT OR IGNORE INTO tenants VALUES (?,?,?,?,?,?)", tenants
)

# ── Users ─────────────────────────────────────────────────────────────────────

users = [
    (1,  1, "admin@acme.com",          "owner", ts(400), ts(1)),
    (2,  1, "ops@acme.com",            "admin", ts(390), ts(0.5)),
    (3,  2, "owner@fashionhub.com",    "owner", ts(300), ts(2)),
    (4,  2, "staff@fashionhub.com",    "staff", ts(280), ts(5)),
    (5,  3, "ceo@gadgetworld.com",     "owner", ts(200), ts(1)),
    (6,  4, "hello@organicbasket.com", "owner", ts(150), ts(10)),
    (7,  5, "admin@techgearpro.com",   "owner", ts(500), ts(0.1)),
    (8,  5, "support@techgearpro.com", "admin", ts(490), ts(3)),
]
cur.executemany(
    "INSERT OR IGNORE INTO users VALUES (?,?,?,?,?,?)", users
)

# ── Products ──────────────────────────────────────────────────────────────────

products = [
    (1,  1, "ACME-001", "Wireless Headphones",     9999,  120, "active", ts(380)),
    (2,  1, "ACME-002", "USB-C Hub 7-in-1",        4999,  45,  "active", ts(375)),
    (3,  1, "ACME-003", "Mechanical Keyboard",     14999, 30,  "active", ts(370)),
    (4,  2, "FH-001",   "Summer Dress",            5999,  200, "active", ts(290)),
    (5,  2, "FH-002",   "Leather Handbag",         12999, 60,  "active", ts(285)),
    (6,  3, "GW-001",   "Smart Watch Pro",         29999, 80,  "active", ts(195)),
    (7,  3, "GW-002",   "Bluetooth Speaker",       7999,  0,   "active", ts(190)),  # out of stock
    (8,  4, "OB-001",   "Organic Coffee Beans 1kg",2499,  500, "active", ts(140)),
    (9,  5, "TG-001",   "Gaming Mouse",            5999,  150, "active", ts(490)),
    (10, 5, "TG-002",   "4K Monitor 27\"",         59999, 25,  "active", ts(485)),
]
cur.executemany(
    "INSERT OR IGNORE INTO products VALUES (?,?,?,?,?,?,?,?)", products
)

# ── Orders & payments (bulk, with anomalies) ──────────────────────────────────

order_rows = []
order_item_rows = []
payment_rows = []

random.seed(42)

order_id = 1
item_id = 1
pay_id = 1

# Normal orders (90% success rate, scattered over last 30 days)
normal_scenarios = [
    (1, "customer1@email.com", 1, 2),
    (1, "customer2@email.com", 2, 1),
    (1, "customer3@email.com", 3, 1),
    (2, "shopper@email.com",   4, 3),
    (2, "buyer@email.com",     5, 1),
    (3, "gadgetfan@email.com", 6, 1),
    (4, "organic@email.com",   8, 4),
    (5, "gamer@email.com",     9, 2),
    (5, "office@corp.com",     10, 1),
    (1, "repeat@email.com",    1, 1),
    (2, "vip@fashionhub.com",  4, 2),
    (5, "streamer@email.com",  9, 1),
]

for i, (tid, email, pid, qty) in enumerate(normal_scenarios):
    unit_price = next(p[4] for p in products if p[0] == pid)
    total = unit_price * qty
    created = ts(random.uniform(1, 25))
    order_rows.append((order_id, tid, email, "paid", total, "USD", created, created))
    order_item_rows.append((item_id, order_id, pid, qty, unit_price))
    payment_rows.append((pay_id, order_id, "stripe", "succeeded", total, None, None, created))
    order_id += 1; item_id += 1; pay_id += 1

# ── Incident window: payment spike failure (last 6 hours — tenant 1 / Stripe) ──

failure_msgs = [
    ("card_declined",       "Your card was declined."),
    ("insufficient_funds",  "Your card has insufficient funds."),
    ("card_declined",       "Your card was declined."),
    ("do_not_honor",        "The bank declined this transaction."),
    ("card_declined",       "Your card was declined."),
    ("processing_error",    "An error occurred while processing your card."),
    ("card_declined",       "Your card was declined."),
]

for i, (code, msg) in enumerate(failure_msgs):
    created = ts(0, hours=random.uniform(0.5, 5.5))
    order_rows.append((order_id, 1, f"fail_customer_{i}@email.com", "cancelled", 9999, "USD", created, created))
    order_item_rows.append((item_id, order_id, 1, 1, 9999))
    payment_rows.append((pay_id, order_id, "stripe", "failed", 9999, code, msg, created))
    order_id += 1; item_id += 1; pay_id += 1

# ── A few pending orders ───────────────────────────────────────────────────────

for i in range(3):
    created = ts(0, hours=random.uniform(0.1, 0.5))
    order_rows.append((order_id, 5, f"pending{i}@email.com", "pending", 5999, "USD", created, created))
    order_item_rows.append((item_id, order_id, 9, 1, 5999))
    payment_rows.append((pay_id, order_id, "stripe", "pending", 5999, None, None, created))
    order_id += 1; item_id += 1; pay_id += 1

cur.executemany("INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?,?,?,?)", order_rows)
cur.executemany("INSERT OR IGNORE INTO order_items VALUES (?,?,?,?,?)", order_item_rows)
cur.executemany("INSERT OR IGNORE INTO payments VALUES (?,?,?,?,?,?,?,?)", payment_rows)

# ── Subscriptions ─────────────────────────────────────────────────────────────

subscriptions = [
    (1, 1, "enterprise", "active",   ts(30), ts(-335), 99900),
    (2, 2, "growth",     "active",   ts(30), ts(-270), 29900),
    (3, 3, "growth",     "past_due", ts(5),  ts(-165), 29900),  # past-due — incident signal
    (4, 4, "starter",    "active",   ts(30), ts(-120), 9900),
    (5, 5, "enterprise", "active",   ts(30), ts(-470), 99900),
    (6, 6, "starter",    "cancelled",ts(30), ts(-70),  0),
]
cur.executemany("INSERT OR IGNORE INTO subscriptions VALUES (?,?,?,?,?,?,?)", subscriptions)

# ── Webhooks ──────────────────────────────────────────────────────────────────

webhook_rows = []
events = ["order.created", "order.paid", "order.fulfilled", "payment.failed", "subscription.updated"]

for i in range(1, 20):
    tid = random.choice([1, 2, 3, 5])
    event = random.choice(events)
    status = "delivered" if random.random() > 0.15 else "failed"
    http_status = 200 if status == "delivered" else random.choice([500, 502, 503, 404])
    attempts = 1 if status == "delivered" else random.randint(2, 5)
    webhook_rows.append((i, tid, event, f"https://hooks.tenant{tid}.com/shopify", status, http_status, attempts, ts(random.uniform(0, 10))))

# Webhook storm during incident (last 4 hours — payment.failed events flooding)
for i in range(20, 32):
    webhook_rows.append((
        i, 1, "payment.failed",
        "https://hooks.acme.com/payments",
        "failed", 503, 5,
        ts(0, hours=random.uniform(1, 4))
    ))

cur.executemany("INSERT OR IGNORE INTO webhooks VALUES (?,?,?,?,?,?,?,?)", webhook_rows)

# ── API logs ─────────────────────────────────────────────────────────────────

api_log_rows = []
endpoints = [
    ("POST", "/api/v1/orders"),
    ("GET",  "/api/v1/orders"),
    ("POST", "/api/v1/payments"),
    ("GET",  "/api/v1/products"),
    ("PUT",  "/api/v1/orders/{id}/fulfil"),
]

log_id = 1
# Normal traffic (last 24 hours)
for _ in range(60):
    method, path = random.choice(endpoints)
    tid = random.choice([1, 2, 3, 5])
    status = random.choices([200, 201, 400, 500], weights=[70, 15, 10, 5])[0]
    duration = random.randint(50, 350)
    api_log_rows.append((log_id, tid, method, path, status, duration, ts(random.uniform(0.5, 24))))
    log_id += 1

# Incident window: POST /api/v1/payments returns 402 / 500 with high latency
for _ in range(25):
    tid = 1
    status = random.choice([402, 500, 500, 502])
    duration = random.randint(1200, 4800)  # slow
    api_log_rows.append((log_id, tid, "POST", "/api/v1/payments", status, duration, ts(0, hours=random.uniform(0.2, 5.5))))
    log_id += 1

cur.executemany("INSERT OR IGNORE INTO api_logs VALUES (?,?,?,?,?,?,?)", api_log_rows)

# ── Error logs ────────────────────────────────────────────────────────────────

error_rows = [
    # Background noise
    (1,  2, "order-service",   "warning",  "Webhook delivery retried",                          None,                                           ts(3)),
    (2,  3, "billing-service", "warning",  "Subscription invoice payment retry scheduled",      None,                                           ts(2)),
    (3,  5, "product-service", "warning",  "Stock level below reorder threshold for GW-002",   None,                                           ts(5)),
    # Incident errors — payment/stripe (last 6 hours)
    (4,  1, "payment-service", "error",    "Stripe API returned 402 for charge attempt",        "StripeCardError: card_declined\n  at chargeCard (payment.js:88)",   ts(0, hours=5)),
    (5,  1, "payment-service", "error",    "Stripe API returned 402 for charge attempt",        "StripeCardError: insufficient_funds\n  at chargeCard (payment.js:88)", ts(0, hours=4.5)),
    (6,  1, "payment-service", "critical", "Payment success rate dropped below 20% threshold",  "AlertManager: p_success=0.14 window=15m",       ts(0, hours=4)),
    (7,  1, "payment-service", "error",    "Stripe webhook signature validation failed",         "WebhookSignatureError: No matching signature",  ts(0, hours=3.5)),
    (8,  1, "payment-service", "critical", "Circuit breaker OPEN: Stripe payment gateway",      "CircuitBreaker: failures=10 threshold=10",      ts(0, hours=3)),
    (9,  1, "order-service",   "error",    "Order creation blocked: payment gateway unavailable","DependencyError: payment-service circuit open", ts(0, hours=2.5)),
    (10, 1, "payment-service", "error",    "Stripe API timeout after 5000ms",                   "TimeoutError: connect ETIMEDOUT 54.187.0.1:443", ts(0, hours=2)),
    (11, 1, "payment-service", "critical", "Stripe API timeout after 5000ms",                   "TimeoutError: connect ETIMEDOUT 54.187.0.1:443", ts(0, hours=1)),
]
cur.executemany("INSERT OR IGNORE INTO error_logs VALUES (?,?,?,?,?,?,?)", error_rows)

conn.commit()
conn.close()

print(f"Database seeded at {DB_PATH}")

# Summary
conn2 = sqlite3.connect(DB_PATH)
cur2 = conn2.cursor()
tables = cur2.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
for (t,) in tables:
    count = cur2.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  {t}: {count} rows")
conn2.close()
