# Technical Support Copilot

An LLM-powered incident diagnostic assistant for multi-tenant SaaS platforms. Ingests an incident description (support ticket, alert, or freeform text) and returns a structured diagnosis: root cause hypothesis, severity, confidence level, recommended actions, and open questions.

Built as a learning project to explore production patterns for agentic AI systems — RAG, agent-to-agent orchestration, structured output, and behavioral evaluation with LLM-as-judge.

---

## Table of Contents

- [Use Case](#use-case)
- [Architecture](#architecture)
- [Key Design Decisions](#key-design-decisions)
- [Evals](#evals)
- [Running the Project](#running-the-project)

---

## Use Case

A support engineer receives an incident report: *"GadgetWorld reports their Bluetooth Speaker (SKU: GW-002) shows as available on the storefront, but customers get 'out of stock' when trying to buy it. The issue has been happening all morning."*

Instead of manually checking the database, runbooks, and APM dashboards, the engineer sends the incident to `POST /incident/analyze`. The agent:

1. Identifies this as a potential data inconsistency → calls the **database subagent** to check stock levels
2. Searches the **runbook knowledge base** for known stock sync issues
3. Returns a structured diagnosis with severity `medium`, confidence `medium`, hypothesis about cache staleness, and a recommended action to force-sync the inventory cache

The response is always a validated Pydantic object — predictable enough to drive a UI, trigger a webhook, or feed into a follow-up automation.

---

## Architecture

```text
POST /incident/analyze
        │
        ▼
┌─────────────────────────────────────────────────────────┐
│                   Orchestrator Agent                     │
│  (LangGraph ReAct loop, structured output, max 25 steps) │
│                                                         │
│  System prompt: routing rules + evidence calibration    │
│  Output schema: IncidentDiagnosis (Pydantic)            │
└──────────┬──────────────────┬──────────────────┬────────┘
           │                  │                  │
           ▼                  ▼                  ▼
   retrieve_context    call_datadog_agent  call_database_agent
   (ChromaDB RAG)      (Datadog subagent)  (SQL subagent)
           │                  │                  │
    Runbook chunks      APM metrics:        Natural language
    embedded with       · latency p75-p99   → SQL → results
    text-embedding-     · error rates       on mocks/MySaaS.db
    3-large             · throughput
```

### Components

| Layer | Technology | Purpose |
| ----- | ---------- | ------- |
| API | FastAPI | REST endpoint, request validation |
| Orchestrator | LangGraph (`create_agent`) | ReAct loop, tool dispatch, structured output |
| Knowledge base | ChromaDB + `text-embedding-3-large` | Runbook retrieval (RAG) |
| Datadog subagent | LangGraph + 4 tools | APM metrics, business name → tenant ID resolution |
| Database subagent | LangChain SQL Agent (`SQLDatabaseToolkit`) | Natural language queries against SaaS DB |
| LLM | `init_chat_model` (provider-agnostic) | GPT-4o-mini default, switchable via env |
| Output schema | Pydantic `IncidentDiagnosis` | Enforced structured response |

### Output Schema

```python
class IncidentDiagnosis(BaseModel):
    severity: Literal["low", "medium", "high", "critical"]
    confidence_level: Literal["low", "medium", "high"]
    hypothesis: str               # root cause hypothesis
    secondary_hypothesis: str     # alternative if primary is uncertain
    evidence: str                 # supporting evidence found
    summary: str
    type: str
    sources_used: List[SourceUsed]         # with relevance_score 0.0–1.0
    actions_recommended: List[ActionsRecommended]
    services_affected: List[ServicesAffected]
    open_questions: List[OpenQuestion]     # explicit uncertainty
```

### Mock Infrastructure

The project ships with a complete mock environment so it runs fully offline:

- **`mocks/MySaaS.db`** — SQLite database with 9 tables: `tenants`, `users`, `products`, `orders`, `payments`, `subscriptions`, `webhooks`, `api_logs`, `error_logs`. Seeded with 6 tenants (including one suspended and one with a `past_due` subscription), realistic order/payment history, and an active payment failure incident window.
- **`MockDatadogClient`** — Returns pre-recorded APM responses matching the simulated incident (Stripe payment spike with p99 latency ~4.8s and 85%+ error rate).
- **`.chroma/`** — Persisted ChromaDB collection with embedded runbooks, loaded at startup.

---

## Key Design Decisions

### Why RAG instead of fine-tuning?

Runbooks and known incident playbooks change frequently — new services, new failure patterns, post-mortems. RAG keeps knowledge **external to the model weights**:

- Add a new runbook with `POST /sources/` — no retraining required
- Retrieved chunks are **cited** in `sources_used.matched_section`, so the agent's reasoning is auditable
- Similarity threshold (`score_threshold=0.5`) prevents retrieval of tangentially related documents from polluting the context

Fine-tuning would bake knowledge into weights (expensive, slow to update) and produce no citations. For a knowledge base that evolves with each incident post-mortem, RAG is the right call.

### Why Agent-to-Agent (A2A)?

The system uses two specialized subagents instead of giving all tools directly to the orchestrator:

**Datadog subagent** has its own focused prompt: *"return metric data only, no diagnosis."* It also handles business name resolution internally (`db_lookup`) so the orchestrator never needs to know a tenant's numeric ID. If the Datadog subagent errors or times out, the orchestrator catches it and continues — the failure is isolated.

**Database subagent** wraps `SQLDatabaseToolkit` which inspects the schema before querying. Giving raw SQL tools to the orchestrator would require it to manage schema discovery on top of incident reasoning — too much in one context.

The subagent boundary enforces **separation of concerns**: the orchestrator reasons about *what evidence to gather*; the subagents handle *how to gather it*.

### Why explicit tool routing in the system prompt?

Without routing rules, the agent often called all three tools for every incident. The system prompt encodes routing as explicit `if/else` rules:

- Performance/latency/availability → Datadog first, then runbooks, optionally DB
- Data inconsistency → DB first, then runbooks
- Single tenant failing all operations → DB first to check account status (suspended accounts aren't bugs)
- Everything else → runbooks only

This cut unnecessary tool calls by ~60% in practice and prevented the `GraphRecursionError` that appeared on billing queries where the agent looped between DB and Datadog indefinitely.

### Why a stop condition in the prompt?

LangGraph's ReAct loop keeps calling tools until the model produces a final response. Without a stop condition, the agent would call tools repeatedly looking for certainty that doesn't exist in the data. The prompt includes:

> *"Once you have results from each required tool (even partial or inconclusive), produce the structured response immediately. Remaining uncertainty goes in `open_questions`, not in more tool calls."*

This was the fix for `GraphRecursionError` — the agent hit the 20-step limit on ambiguous incidents. After adding the stop condition, the recursion limit became irrelevant in practice.

### Why structured output via Pydantic?

`create_agent(..., response_format=IncidentDiagnosis)` uses LangGraph's built-in structured output mode, which enforces the schema at the framework level — not just in the prompt. Benefits:

- The API response is always valid and typed — no parsing errors downstream
- `field_validator` normalizes LLM output (accepts "alta", "high", "ALTA" → `"high"`)
- Tests can assert specific fields without parsing free text

---

## Evals

### Why evaluate LLM agents differently from regular software?

Unit tests verify that code does what it's told. For an LLM agent, "what it's told" is a probabilistic natural language prompt — so you can't assert exact output. The eval suite uses a **two-layer approach**:

#### Layer 1 — Deterministic structural checks

Assert facts that must be true regardless of LLM variability:

- Severity falls within the expected range for the incident type
- Confidence is `low` or `medium` for ambiguous incidents (the agent shouldn't be overconfident)
- The agent actually used the required data sources
- At least one action is recommended
- Edge cases produce at least one open question

#### Layer 2 — LLM-as-judge

A second LLM (GPT-4o-mini with `temperature=0`) evaluates whether the generated hypothesis identifies the correct root cause. It returns a structured score:

```python
class _HypothesisScore(BaseModel):
    score: int  # 1–5
    reasoning: str
```

Score interpretation:

- **5** — Hypothesis matches ground truth in both direction and key details
- **4** — Correct direction, minor omissions
- **3** — Correct direction, significant details missing (minimum passing score)
- **2** — Partially related but wrong root cause
- **1** — Completely wrong or no hypothesis

Minimum passing score: **3/5** — the agent needs to point in the right direction even if it can't infer every detail from the available data.

### Dataset

10 eval cases in [`tests/fixtures/eval_dataset.json`](tests/fixtures/eval_dataset.json):

| ID | Category | Title | Key signal |
| -- | -------- | ----- | ---------- |
| eval-001 | normal | Stripe payment spike | 7 failed payments, `card_declined`/`do_not_honor` on valid cards |
| eval-002 | normal | High latency on order listing | GET /orders >10s for all tenants |
| eval-003 | normal | Checkout blocked by circuit breaker | `CircuitBreaker: failures=10`, Stripe timeouts |
| eval-004 | normal | Webhook delivery failure | `payment.failed` events not reaching Acme Store ERP |
| eval-005 | normal | Stock inconsistency | Product shows available, purchase fails with "out of stock" |
| eval-006 | normal | Auth failure post-deploy | 401 in us-east-1 only, 20 min after v3.4.2 deploy |
| eval-007 | normal | Subscription wrongly past_due | GadgetWorld `past_due` with no failed payments on record |
| eval-008 | edge case | Multi-service intermittent failures | Random 2-3 min failures across 3 services, self-recovering |
| eval-009 | edge case | Suspended tenant reports "incident" | BeautyBliss can't access anything — account is suspended |
| eval-010 | edge case | Soft latency degradation, no errors | p99 4× baseline, 0% error rate — pre-incident signal |

Each case has: `severity` range, `confidence_level` range, `required_sources`, `min_open_questions`, `min_actions`, and `ground_truth_hypothesis`.

### Bugs Found During Eval

Running the eval suite against the first version of the agent revealed 3 real bugs:

| Bug | Symptom in eval | Fix |
| --- | --------------- | --- |
| **GraphRecursionError on billing queries** | eval-007 crashed — agent looped between DB and Datadog | Added explicit stop condition to system prompt; increased recursion limit to 25 |
| **Confidence inflation on ambiguous incidents** | eval-008 returned `high` confidence despite multi-service random failures with no known cause | Added exception rule: "if the incident explicitly describes random, intermittent, multi-service failures with no known cause, maximum confidence is `medium`" |
| **Weak hypothesis on exclusionary evidence** | eval-001 didn't call out Stripe specifically when PayPal was working fine | Added "exclusionary evidence" rule: "if the incident states failures occur exclusively with one gateway while another works, the hypothesis must identify that gateway as the cause" |

### Running Evals

```bash
# Full eval run (uses GPT-4o-mini, results cached in .langchain_eval_cache.db)
make evals

# Run specific eval cases
pytest tests/evals/ -k "eval-007 or eval-008" -v

# Invalidate cache (forces fresh LLM calls)
rm .langchain_eval_cache.db
```

The cache (`SQLiteCache`) means re-running the same cases after a code change only calls the LLM for cases whose inputs changed. Running the full suite the second time costs ~$0.

### Current Score

```text
tests/unit/           37/37 passed   (deterministic, ~3s)
tests/evals/          47/47 passed   (~5 min, cached)
```

---

## Running the Project

### Prerequisites

- Python 3.11+
- OpenAI API key (for embeddings + LLM)

### Setup

```bash
# 1. Clone and create virtual environment
git clone <repo-url>
cd ts-copilot
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

`.env` variables:

```bash
OPENAI_API_KEY=sk-...

# Optional overrides (defaults shown)
MODEL_NAME=gpt-4o-mini
MODEL_PROVIDER=openai          # or anthropic, mistral, etc.
DATABASE_URL=sqlite:///mocks/MySaaS.db
DATADOG_CLIENT_CLASS=mock      # use 'mock' for local dev
```

### Seed the mock database

```bash
python mocks/seed_db.py
```

This creates `mocks/MySaaS.db` with 6 tenants, ~40 orders, payment history, subscriptions, webhooks, and error logs — including an active payment failure incident window.

### Start the API

```bash
uvicorn main:app --reload
```

API available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

### Example request

```bash
curl -X POST http://localhost:8000/incident/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "incident": "Acme Store is getting 7 consecutive failed payments in the last hour. Customers report card_declined errors but insist their cards are valid. PayPal is not affected.",
    "platform": "paperclip"
  }'
```

### Index the built-in runbook

The API indexes files from `mocks/runbooks/`. The default (no body) loads `runbook_001.txt`:

```bash
# Index the default runbook (runbook_001.txt)
curl -X POST http://localhost:8000/sources/

# Index a specific file from mocks/runbooks/
curl -X POST http://localhost:8000/sources/ \
  -H "Content-Type: application/json" \
  -d '{"source": "runbook_002.txt"}'
```

### Run tests

```bash
# Unit tests (fast, no API calls)
make test

# Quality evals (uses GPT-4o-mini, cached)
make evals
```

### Switch to Anthropic

```bash
# In .env
MODEL_NAME=claude-haiku-4-5-20251001
MODEL_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

No code changes required. `init_chat_model` handles provider routing.

---

## Project Structure

```text
├── main.py                          # FastAPI app entrypoint
├── routers/
│   ├── incident.py                  # POST /incident/analyze
│   └── source.py                    # POST /sources/ (add runbooks)
├── controllers/
│   └── analyze_incident_controller.py  # Agent construction + execution
├── schemas/
│   ├── incident.py                  # IncidentDiagnosis + validators
│   └── source.py                    # IndexSourceRequest
├── clients/
│   ├── datadog.py                   # DatadogClient protocol + MockDatadogClient
│   └── database.py                  # SQLDatabaseClient (natural language → SQL)
├── prompts/
│   ├── incident_system.md           # Orchestrator system prompt (routing + evidence rules)
│   └── datadog_agent_system.md      # Datadog subagent system prompt
├── config/
│   ├── settings.py                  # Pydantic Settings (env vars)
│   ├── chroma.py                    # ChromaDB vector store setup
│   └── platforms.py                 # Platform-specific prompt variables
├── mocks/
│   ├── MySaaS.db                    # Seeded SQLite database
│   ├── seed_db.py                   # Database seed script
│   └── datadog_apm.py               # Pre-recorded Datadog mock responses
├── tests/
│   ├── unit/                        # Fast deterministic tests (37 tests)
│   │   ├── test_input_validation.py
│   │   ├── test_pipeline_stability.py
│   │   └── test_tool_registration.py
│   └── evals/                       # Quality evals with LLM-as-judge (47 tests)
│       ├── conftest.py              # GPT-4o-mini + SQLiteCache setup
│       └── test_hypothesis_accuracy.py
├── tests/fixtures/
│   └── eval_dataset.json            # 10 eval cases with ground truth hypotheses
├── .chroma/                         # Persisted ChromaDB vector store
├── Makefile                         # make test / make evals
└── pytest.ini                       # Test config + markers
```
