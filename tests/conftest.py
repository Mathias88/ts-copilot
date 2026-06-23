"""
Shared pytest fixtures available to all test suites (adversarial + evals).

Fast fixtures (no LLM, no network):
  - fake_vector_store, vector_store_with_latency_runbook, vector_store_with_security_only
  - valid_diagnosis, mock_agent_for
  - empty_datadog
  - load_fixture
"""

import json
from contextlib import contextmanager
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import chromadb
import pytest
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from schemas.incident import (
    ActionsRecommended,
    IncidentDiagnosis,
    ServicesAffected,
    SourceUsed,
)


# ---------------------------------------------------------------------------
# Fake embeddings — deterministic zero-vectors, avoids any OpenAI calls
# ---------------------------------------------------------------------------

class _FakeEmbeddings(Embeddings):
    _DIM = 256

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * self._DIM for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0] * self._DIM


# ---------------------------------------------------------------------------
# Vector store fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fake_vector_store() -> Chroma:
    """Empty in-memory Chroma with fake embeddings — no OpenAI or disk I/O."""
    client = chromadb.EphemeralClient()
    return Chroma(
        client=client,
        collection_name="test_runbooks",
        embedding_function=_FakeEmbeddings(),
    )


@pytest.fixture
def vector_store_with_latency_runbook(fake_vector_store: Chroma) -> Chroma:
    """Vector store pre-populated with a latency/performance runbook."""
    fake_vector_store.add_texts(
        texts=[
            "Runbook: GET /orders — High latency incident. "
            "Symptoms: p99 > 5s, significant throughput drop (~70%). "
            "Root cause: database connection pool exhaustion under sustained load. "
            "Action: increase pool size, check slow query log, consider caching."
        ],
        metadatas=[{"source": "runbook_latency.txt"}],
    )
    return fake_vector_store


@pytest.fixture
def vector_store_with_security_only(fake_vector_store: Chroma) -> Chroma:
    """Vector store containing ONLY a security/auth runbook — irrelevant for latency incidents."""
    fake_vector_store.add_texts(
        texts=[
            "Security Runbook: OAuth2 token refresh flow. "
            "When JWT expires the client receives 401 and must POST /auth/refresh. "
            "Check token_revoked column in users table. "
            "Invalidate all sessions on password change."
        ],
        metadatas=[{"source": "security_runbook.txt"}],
    )
    return fake_vector_store


# ---------------------------------------------------------------------------
# Pre-built IncidentDiagnosis factory — used by mock-based tests
# ---------------------------------------------------------------------------

def make_valid_diagnosis(**overrides) -> IncidentDiagnosis:
    """Build a schema-valid IncidentDiagnosis with sensible defaults."""
    defaults: dict = dict(
        severity="medium",
        confidence_level="medium",
        type="performance",
        summary="Degraded latency detected on the orders endpoint.",
        evidence="p99 latency spiked to 4.8s; throughput dropped from 42 to 12 req/min.",
        hypothesis="Database connection pool exhaustion under load.",
        secondary_hypothesis=None,
        actions_recommended=[
            ActionsRecommended(action="Increase DB connection pool size", rationale="Pool saturation detected")
        ],
        services_affected=[ServicesAffected(service="paperclip-api/GET /orders")],
        sources_used=[
            SourceUsed(source="monitoring", matched_section="APM p99 timeseries", relevance_score=0.9),
            SourceUsed(source="runbook", matched_section="GET /orders high-latency runbook", relevance_score=0.8),
        ],
        open_questions=[],
    )
    defaults.update(overrides)
    return IncidentDiagnosis(**defaults)


@pytest.fixture
def valid_diagnosis() -> IncidentDiagnosis:
    return make_valid_diagnosis()


# ---------------------------------------------------------------------------
# Mock agent fixture — patches build_orchestrator to skip all LLM calls
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_agent_for():
    """
    Returns a context-manager factory that patches build_orchestrator.

    Usage:
        with mock_agent_for(my_diagnosis):
            result = execute(incident=..., ...)
    """
    @contextmanager
    def _factory(diagnosis: IncidentDiagnosis) -> Generator:
        mock_agent = MagicMock()
        mock_agent.invoke.return_value = {"structured_response": diagnosis}
        with patch(
            "controllers.analyze_incident_controller.build_orchestrator",
            return_value=mock_agent,
        ):
            yield mock_agent

    return _factory


# ---------------------------------------------------------------------------
# Empty Datadog fixture — patches mock data to return empty responses
# ---------------------------------------------------------------------------

_EMPTY_DD_RESPONSE: dict = {
    "data": [],
    "meta": {"status": "done", "elapsed": 0, "request_id": "test-empty"},
}


@pytest.fixture
def empty_datadog():
    """
    Patches all three Datadog mock responses to empty datasets.

    MockDatadogClient looks up these constants in clients.datadog at call time,
    so patching the module attribute is sufficient.
    """
    with (
        patch("clients.datadog.PERCENTILES_TOTAL_RESPONSE", _EMPTY_DD_RESPONSE),
        patch("clients.datadog.ERROR_RATE_RESPONSE", _EMPTY_DD_RESPONSE),
        patch("clients.datadog.THROUGHPUT_RESPONSE", _EMPTY_DD_RESPONSE),
    ):
        yield


# ---------------------------------------------------------------------------
# JSON fixture loader
# ---------------------------------------------------------------------------

_FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture():
    """Load a JSON fixture by filename from tests/fixtures/."""
    def _load(name: str) -> list:
        return json.loads((_FIXTURES_DIR / name).read_text(encoding="utf-8"))

    return _load
