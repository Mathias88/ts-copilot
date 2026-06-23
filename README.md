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
- [License](#license)
- [Technical Overview](docs/technical-overview.md) — agent architecture and generative AI concepts catalogue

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
┌───────────────────────────────────────────────────────────────────────┐
│                           Orchestrator Agent                          │
│        (LangChain ReAct loop, structured output, max 10 steps)        │
│                                                                       │
│          System prompt: evidence calibration + stop condition         │
│              Output schema: IncidentDiagnosis (Pydantic)              │
└───────────────────────┬───────────────────────┬───────────────────────┘
            │                       │                       │
            ▼                       ▼                       ▼
  call_knowledge_agent     call_datadog_agent      call_database_agent
     (ChromaDB RAG)        (Datadog subagent)        (SQL subagent)
            │                       │                       │
     Runbook chunks           APM metrics:          Natural language
      embedded with         · latency p75-p99        → SQL → results
     text-embedding-          · error rates        on mocks/MySaaS.db
         3-large              · throughput
```

### Components

| Layer | Technology | Purpose |
| ----- | ---------- | ------- |
| API | FastAPI | REST endpoint, request validation |
| Orchestrator | LangChain | ReAct loop, tool dispatch, structured output |
| Knowledge base | ChromaDB + `text-embedding-3-large` | Runbook/knowledge-base lookup (RAG) |
| Datadog subagent | Datadog Agent + 4 tools | APM metrics, business name → tenant ID resolution |
| Database subagent | SQL Agent | Natural language queries against SaaS DB |
| LLM | provider-agnostic | GPT-4o-mini default, switchable via env |
| Output schema | Pydantic | Enforced structured response |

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

The system uses three specialized subagents instead of giving all tools directly to the orchestrator — but the main reason isn't isolation, it's **pluggability**. Every subagent registers behind a `Skill` in `agents/registry.py` (`datadog-metrics`, `database-evidence`, `knowledge-base`), and the orchestrator never imports a subagent by name — it just asks the registry "who provides this skill?" (`all_skill_ids()` + `capability()` in `agents/orchestrator.py`). That indirection is what lets the same orchestrator adapt to whatever stack a given company actually runs, without touching orchestrator code:

- A company on **New Relic instead of Datadog** would register a different agent behind the metrics skill, not rewrite the orchestrator.
- A company using **Grafana + Loggly** instead of an APM vendor would do the same for logs/metrics.
- A company with **only internal documentation** and no APM or queryable database would simply never register those skills — `build_orchestrator` skips any skill with no registered capability (`except ValueError: continue`) instead of failing, so the orchestrator just binds fewer tools and reasons from whatever evidence sources actually exist.

`agents/datadog_agent.py` already proves this concept end-to-end today: the `datadog-metrics` skill has two interchangeable implementations (`mock` and `mcp`, picked via `DATADOG_AGENT_VARIANT`) behind the exact same skill interface — the orchestrator's code doesn't change at all when swapping one for the other.

On top of that pluggability, each subagent also gets a narrow, focused responsibility:

**Datadog subagent** has its own focused prompt: *"return metric data only, no diagnosis."* It also handles business name resolution internally (`db_lookup`) so the orchestrator never needs to know a tenant's numeric ID. If the Datadog subagent errors or times out, the orchestrator catches it and continues — the failure is isolated.

**Database subagent** wraps `SQLDatabaseToolkit` which inspects the schema before querying. Giving raw SQL tools to the orchestrator would require it to manage schema discovery on top of incident reasoning — too much in one context.

**Knowledge subagent** searches runbooks, postmortems, and internal documentation via RAG over ChromaDB, returning cited fragments — not a diagnosis — so the orchestrator decides how much weight that evidence deserves.

The subagent boundary enforces **separation of concerns**: the orchestrator reasons about *what evidence to gather*; the subagents handle *how to gather it*.

### Why no explicit tool routing in the system prompt anymore?

Earlier versions encoded routing as hand-written `if/else` rules in the system prompt ("performance issue → Datadog first, then runbooks..."). That coupled the orchestrator's prompt to specific tool names and incident categories — the opposite of what an Agent Card catalog is for. The routing block was removed; tool selection now relies on each tool's own description (sourced from `Skill.description` in the AgentCard catalog, see `agents/registry.py`) plus the LLM's own judgment.

The orchestrator currently binds **all** registered skills unconditionally (`all_skill_ids()` in `agents/orchestrator.py`) rather than filtering by incident content — not because filtering wasn't tried, but because validating it exposed real problems (missing tools due to imperfect matching, no recovery path) that don't pay for themselves at 3 skills.

### Why a stop condition in the prompt?

LangChain's ReAct loop keeps calling tools until the model produces a final response. Without a stop condition, the agent would call tools repeatedly looking for certainty that doesn't exist in the data. The prompt's `<uso_de_herramientas>` section includes an explicit closing rule:

> *"El número máximo de llamadas a herramientas en este turno es igual al número de herramientas disponibles. En cuanto llamaste a cada una una vez (o decidiste que ninguna aplica), dejá de llamar herramientas y producí la respuesta estructurada inmediatamente."*

This is the fix for `GraphRecursionError` (recursion limit: 10, see `config/settings.py`) — it reappeared when the old routing block (which had its own stop condition baked in) was removed, and was fixed by making this rule explicit and generic instead of tied to specific tool names. Validated against both Mistral and GPT-4o-mini with zero recursion errors across the full eval suite.

### Why structured output via Pydantic?

`create_agent(..., response_format=IncidentDiagnosis)` uses LangChain's built-in structured output mode, which enforces the schema at the framework level — not just in the prompt. Benefits:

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
| **GraphRecursionError on billing queries** | eval-007 crashed — agent looped between DB and Datadog | Added explicit stop condition to system prompt |
| **Confidence inflation on ambiguous incidents** | eval-008 returned `high` confidence despite multi-service random failures with no known cause | Added exception rule: "if the incident explicitly describes random, intermittent, multi-service failures with no known cause, maximum confidence is `medium`" |
| **Weak hypothesis on exclusionary evidence** | eval-001 didn't call out Stripe specifically when PayPal was working fine | Added "exclusionary evidence" rule: "if the incident states failures occur exclusively with one gateway while another works, the hypothesis must identify that gateway as the cause" |

A 4th instance of the same recursion bug resurfaced later, after removing the
if/else routing block described above — this time under adversarial
prompt-injection inputs, against Mistral specifically. Fixed the same way:
an explicit, generic stop condition (not tied to specific tool names) in
`<uso_de_herramientas>`.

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
tests/unit/ + tests/adversarial/    63/63 passed    (deterministic, mocked LLM, ~3s)
tests/evals/ (80 total) vs GPT-4o-mini    71/80 passed   (~40 min, real API calls)
tests/evals/ (80 total) vs Mistral        58/80 passed   (~40 min, real API calls)
```

Remaining failures are LLM-judgment gaps (hypothesis scoring, source
documentation under empty-data fallbacks), not structural bugs — none
reproduce `GraphRecursionError`.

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
├── main.py                          # FastAPI app entrypoint (uvicorn main:app)
├── run.py                           # Dev runner: uvicorn with scoped reload_dirs
├── routers/
│   ├── incident.py                  # POST /incident/analyze
│   └── source.py                    # POST /sources/ (add runbooks)
├── controllers/
│   ├── analyze_incident_controller.py  # Input validation + execute() entrypoint
│   └── post_source_controller.py    # Runbook indexing entrypoint
├── agents/
│   ├── registry.py                  # In-memory A2A-style discovery (AgentCard/register/resolve)
│   ├── llm.py                       # Shared model/rate-limiter/system-content helpers
│   ├── orchestrator.py              # Orchestrator agent construction
│   ├── datadog_agent.py             # Datadog subagent (mock + mcp variants) + call_datadog_agent tool
│   ├── database_agent.py            # call_database_agent tool
│   └── knowledge_agent.py           # RAG subagent (runbooks) + call_knowledge_agent tool
├── schemas/
│   ├── incident.py                  # IncidentDiagnosis + validators
│   └── source.py                    # IndexSourceRequest
├── clients/
│   ├── datadog.py                   # DatadogClient protocol + MockDatadogClient
│   ├── datadog_mcp.py                # Loads tools from the real Datadog MCP server (HTTP)
│   └── database.py                  # SQLDatabaseClient (natural language → SQL)
├── security/
│   └── sql_validator.py             # SELECT-only allowlist guard in front of the SQL subagent
├── monitoring/
│   └── cost_tracker.py              # Per-request token/cost accounting callback
├── prompts/
│   ├── incident_system.md           # Orchestrator system prompt (routing + evidence rules)
│   ├── datadog_agent_system.md      # Datadog subagent system prompt (mock variant)
│   ├── datadog_agent_mcp_system.md  # Datadog subagent system prompt (real MCP variant)
│   └── knowledge_agent_system.md    # Knowledge base subagent system prompt
├── config/
│   ├── settings.py                  # Pydantic Settings (env vars)
│   ├── chroma.py                    # ChromaDB vector store setup
│   └── platforms.py                 # Platform-specific prompt variables
├── mocks/
│   ├── MySaaS.db                    # Seeded SQLite database
│   ├── seed_db.py                   # Database seed script
│   ├── datadog_apm.py               # Pre-recorded Datadog mock responses
│   └── runbooks/                    # Source runbooks indexed into ChromaDB
├── docs/
│   └── technical-overview.md        # Agent architecture & GenAI concepts catalogue
├── tests/
│   ├── unit/                        # Fast deterministic tests, mocked LLM
│   ├── adversarial/                 # Robustness tests: injection, edge cases, fallbacks
│   ├── evals/                       # Quality evals with LLM-as-judge (real API calls)
│   ├── fixtures/                    # Eval dataset + adversarial input fixtures
│   └── conftest.py                  # Shared mocks: fake embeddings, mock_agent_for
├── conftest.py                       # Root pytest config
├── .chroma/                         # Persisted ChromaDB vector store
├── Makefile                         # make test / make evals
└── pytest.ini                       # Test config + markers
```

---

## License

[PolyForm Noncommercial License 1.0.0](LICENSE) — free to use, modify, and
share for any noncommercial purpose. Commercial use requires a separate
agreement with the copyright holder.
