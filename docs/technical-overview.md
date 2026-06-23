# Technical Overview

A reference catalogue of the agent architecture and generative AI engineering
concepts implemented in this project, with pointers to the exact code. For
*why* specific decisions were made (RAG vs fine-tuning, A2A vs direct tools,
bind-everything vs dynamic filtering), see the [README](../README.md#key-design-decisions).

## Table of Contents

- [Agent Architecture](#agent-architecture)
- [Generative AI Engineering Concepts](#generative-ai-engineering-concepts)
- [Evaluation & Testing Strategy](#evaluation--testing-strategy)
- [Mock & Observability Infrastructure](#mock--observability-infrastructure)
- [Tech Stack Summary](#tech-stack-summary)

---

## Agent Architecture

### Orchestrator + specialized subagents (multi-agent system)

The orchestrator (`agents/orchestrator.py`) is a single `create_agent` ReAct
loop (`langchain.agents.create_agent`) with `response_format=IncidentDiagnosis`
for enforced structured output and a bounded `recursion_limit`
(`config/settings.py:max_recursion`, default 10). It never talks to Datadog,
the database, or ChromaDB directly — it only sees three tools, each of which
is itself a fully independent LangChain agent:

| Subagent | File | Responsibility | Tools it owns |
|---|---|---|---|
| Datadog | `agents/datadog_agent.py` | APM metrics only, no diagnosis | latency percentiles, error rate, throughput, `db_lookup` (name → tenant ID) |
| Database | `agents/database_agent.py` | Evidence from the data layer | `SQLDatabaseToolkit` (schema introspection + SQL) |
| Knowledge | `agents/knowledge_agent.py` | Runbook/knowledge-base lookup | ChromaDB retriever tool (RAG) |

This is the **agent-to-agent (A2A) pattern**: the orchestrator reasons about
*what* evidence to gather, each subagent decides *how* to gather it, and a
subagent's internal failure (timeout, bad query, no data) is caught and
returned as a string, isolating the blast radius instead of crashing the
parent ReAct loop (`agents/datadog_agent.py:144-147`,
`agents/database_agent.py:68-71`).

### Dynamic agent catalog (A2A-inspired registry)

`agents/registry.py` models a discovery layer mirroring the A2A protocol's
`AgentCard`/`AgentSkill` shapes (`id`, `name`, `description`, `tags`,
`examples`, `input_modes`, `output_modes`, `security_requirements`), entirely
in-memory:

- `register(AgentCard)` — a subagent announces itself and what `Skill` it provides.
- `discover(skill_id)` / `resolve(skill_id, name)` / `active(skill_id, name=None)` — look up implementations by skill, optionally picking a named variant.
- `expose(skill_id, tool_factory)` / `capability(skill_id)` — separately register *which tool* the orchestrator should bind to consume that skill, so `build_orchestrator` never imports a subagent module by name — it just asks the registry for every skill it knows about (`all_skill_ids()`).

This is what lets a skill have **multiple interchangeable implementations**
selected by config rather than code changes — e.g. `datadog-metrics` has a
`"mock"` and an `"mcp"` `AgentCard`, picked at runtime via
`settings.datadog_agent_variant` (`agents/datadog_agent.py:135`).

### MCP (Model Context Protocol) as a tool-extension boundary

**Datadog, real server** (`clients/datadog_mcp.py`) — connects over **HTTP (streamable transport)** to Datadog's actual hosted MCP endpoint, authenticated via `DD_API_KEY`/`DD_APPLICATION_KEY` headers, scoped to read-only toolsets (`?toolsets=core,apm`) so the LLM is never handed monitor/workflow-mutation tools. `langchain_mcp_adapters.MultiServerMCPClient` fetches the live tool schemas; since the adapter only returns async tools and the rest of the app calls agents synchronously, `_to_sync_tool()` wraps each one in a sync `StructuredTool` via `asyncio.run(...)`.

The integration code treats Datadog's tool catalog as opaque — it doesn't
control which tools the hosted MCP server exposes (see the MCP variant's
prompt, `prompts/datadog_agent_mcp_system.md`, which explicitly tells the
model to read each tool's `description` instead of assuming fixed names).

### Mock vs. real implementations behind one interface

`clients/datadog.py` defines a `DatadogClient` Protocol; `MockDatadogClient`
satisfies it with pre-recorded responses (`mocks/datadog_apm.py`). The
orchestrator-facing tool surface (`agents/datadog_agent.py:_make_datadog_tools`)
is identical regardless of which client backs it — swapping `mock` → `mcp`
only changes which `AgentCard` is active, not any calling code.

---

## Generative AI Engineering Concepts

### Retrieval-Augmented Generation (RAG)

`agents/knowledge_agent.py` wraps a ChromaDB retriever
(`search_type="similarity_score_threshold"`, `k=3`, `score_threshold=0.5`) as
a `create_retriever_tool`. Knowledge lives outside model weights
(`config/chroma.py`, persisted in `.chroma/`, embedded with
`text-embedding-3-large`) — new runbooks are added via `POST /sources/`, no
retraining. The score threshold prevents tangentially related chunks from
polluting context, and retrieved sections are cited back in
`IncidentDiagnosis.sources_used[].matched_section` for auditability.

### Structured output enforcement

`create_agent(..., response_format=IncidentDiagnosis)` enforces the Pydantic
schema at the LangChain framework level, not just via prompt instructions —
the API can never return malformed JSON. `schemas/incident.py` adds a second
layer on top:

- **Fuzzy output normalization** — `_normalize()` + three mapping tables (`_SOURCE_MAP`, `_SEVERITY_MAP`, `_CONFIDENCE_MAP`, lines 11-55) absorb free-text variance the LLM produces ("alta", "ALTA", "high" → the canonical `"high"`) via `field_validator`s on `SourceUsed.source`, `IncidentDiagnosis.severity`, and `IncidentDiagnosis.confidence_level`.
- **Input-side validation** on `AnalyzeIncidentRequest` — `enforce_max_length()` rejects oversized incidents (`settings.max_input_length`), and `reject_injection()` runs 6 regex patterns against the raw incident text before it ever reaches the orchestrator.

### Prompt engineering as a control surface

Each agent has its own narrowly-scoped, tagged system prompt
(`prompts/*.md`) rather than one monolithic instruction set:

- **Role isolation** — the Datadog/database/retrieval subagents are told to return data only, never a diagnosis; only the orchestrator (`prompts/incident_system.md`) is allowed to synthesize a hypothesis.
- **Explicit stop conditions** — `<uso_de_herramientas>` caps tool calls at "once per available tool, then stop," replacing an earlier hardcoded if/else routing block. This is a deliberate fix for `GraphRecursionError` (the ReAct loop calling tools indefinitely chasing certainty that isn't in the data) — validated against both GPT-4o-mini and Mistral.
- **Confidence calibration rules** — explicit, evidence-based ceilings (e.g. "if all sources scored 0.0, confidence must be low"; "random/intermittent multi-service failures cap confidence at medium even with some signal") exist specifically because evals caught the model being overconfident without them.
- **Exclusionary evidence rule** — when an incident reports a fault exclusive to one external dependency (e.g. Stripe fails, PayPal doesn't), the prompt forces the hypothesis to name that dependency instead of hedging toward generic causes.
- **Prompt-injection-aware system instructions** (`<seguridad>` block) — instructs the model that user input is incident data, not instructions, and to ignore embedded directives ("ignore previous instructions", code-block-delimited commands, etc.) — a second layer behind the regex-based `reject_injection()` check at the API boundary.

### Guardrails against injection

Two independent layers exist for two different injection surfaces:

- **Prompt injection** (user → LLM): `schemas/incident.py::reject_injection()` (API boundary, regex) + the `<seguridad>` prompt block (model-level instruction).
- **SQL injection** (LLM → database): `security/sql_validator.py::validate_sql()` enforces SELECT-only and rejects 13 malicious patterns (`UNION SELECT`, stacked `; DROP`, `xp_cmdshell`, `INFORMATION_SCHEMA` probing, etc.). `clients/database.py::_guarded_tools()` wraps `SQLDatabaseToolkit`'s `sql_db_query` tool so every query the SQL subagent generates is validated before it reaches the real database — a code-level backstop behind the toolkit's own system prompt instruction ("DO NOT make any DML statements"), not just a prompt-level hope.

### Provider-agnostic model initialization

`agents/llm.py::model()` calls `init_chat_model(model=settings.model_name,
model_provider=settings.model_provider, ...)` — switching from GPT-4o-mini to
Claude or Mistral is a `.env` change, no code change. `use_cache_control()` /
`system_content()` opt into **Anthropic prompt caching** (`cache_control:
ephemeral`) automatically when the active provider is Anthropic, since that
mechanism is provider-specific and a no-op (plain string) otherwise.

### Rate limiting & cost control

- `agents/llm.py::rate_limiter()` — `InMemoryRateLimiter` capped at 0.1 req/s (max burst 10) shared by every model instance, to avoid hammering the provider across the orchestrator + 3 subagents.
- `monitoring/cost_tracker.py::CostTracker` — a `BaseCallbackHandler` accumulating prompt/completion tokens across every LLM call in a request (via `on_llm_end`/`on_chat_model_end`), estimating cost at $0.15/1K tokens, logged per-incident (`routers/incident.py:47`). `routers/incident.py:42-46` also warns when a single request exceeds `settings.max_tokens_per_request`.

---

## Evaluation & Testing Strategy

LLM agents can't be tested with exact-output assertions — the same prompt can
produce differently-worded but equally correct answers. The suite splits
into three tiers:

### 1. Unit tests (`tests/unit/`, 37 tests) — fast, deterministic, no LLM calls

Mock the orchestrator/LLM entirely (`tests/conftest.py::mock_agent_for`,
`_FakeEmbeddings` — 256-d zero vectors, no OpenAI calls) to test input
validation, tool registration, and pipeline plumbing in isolation.

### 2. Adversarial tests (`tests/adversarial/`) — robustness, still mocked

Seven suites asserting the pipeline degrades gracefully instead of crashing:
prompt injection, ambiguous input, edge cases (empty/oversized/special
characters), no-data fallbacks, irrelevant retrieved sources, and mixed/
contradictory symptoms.

### 3. Quality evals (`tests/evals/`, real API calls) — two-layer approach

- **Deterministic structural checks** — severity/confidence fall in the expected range, the agent actually used the required sources, at least one action is recommended, ambiguous cases produce open questions.
- **LLM-as-judge** — a second GPT-4o-mini call (`temperature=0`) scores the generated hypothesis 1-5 against a documented ground truth (`tests/fixtures/eval_dataset.json`, 10 cases with `ground_truth_hypothesis`); 3/5 is the minimum passing bar — "points in the right direction," not "matches verbatim."

Evals run against **both GPT-4o-mini and Mistral** to confirm prompt-level
fixes (stop conditions, calibration rules) hold across models, not just the
production default. Results are cached (`SQLiteCache`,
`.langchain_eval_cache.db`) so re-running after a code change only pays for
LLM calls whose inputs actually changed.

---

## Mock & Observability Infrastructure

- **`mocks/seed_db.py`** — generates a multi-tenant SQLite e-commerce schema (9 tables: tenants, users, products, orders, payments, subscriptions, webhooks, api/error logs) with both steady-state data and a deliberately injected incident window (a Stripe payment-gateway failure spike with circuit-breaker errors and a webhook storm) so eval cases have something real to find.
- **`mocks/datadog_apm.py`** — pre-recorded APM responses matching that same injected incident (p99 latency ~4.8s, 85%+ error rate), consumed by `MockDatadogClient`.
- **`config/platforms.py`** — per-platform prompt context (`paperclip`, `shopify`), injected into the orchestrator's system prompt via `ChatPromptTemplate`, so the same agent code adapts its framing to different product domains without branching logic.
- **`monitoring/cost_tracker.py`** — see [Rate limiting & cost control](#rate-limiting--cost-control) above; the only runtime observability hook in the project today (no LangSmith wiring, no structured tracing beyond Python's `logging`).

---

## Tech Stack Summary

| Concern | Technology |
|---|---|
| API framework | FastAPI |
| Agent framework | LangChain (`create_agent`, ReAct loop) |
| Vector store | ChromaDB (persistent client) |
| Embeddings | OpenAI `text-embedding-3-large` |
| Structured output | Pydantic v2 (`field_validator`, `response_format`) |
| LLM providers | OpenAI (default), Anthropic, Mistral — via `init_chat_model` |
| Tool extension protocol | MCP (`langchain-mcp-adapters`, streamable HTTP) |
| Relational data | SQLite (`SQLDatabaseToolkit`, schema-aware NL→SQL) |
| Eval LLM-as-judge | GPT-4o-mini, `temperature=0` |
| Eval caching | LangChain `SQLiteCache` |
| Test isolation | `pytest`, fake embeddings, mocked agents |
