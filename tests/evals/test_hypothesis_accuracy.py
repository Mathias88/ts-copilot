"""
Quality evals: hypothesis accuracy scoring against the eval dataset.

10 casos documentados (7 normales + 3 edge cases) con hipótesis esperada.

Dos capas de verificación por caso:

  Capa 1 — Assertions determinísticas (sin costo extra):
    severity, confidence_level, required_sources, min_open_questions, min_actions.
    Verifican estructura y comportamiento observable del agente (¿consultó las
    herramientas correctas? ¿expresó incertidumbre cuando correspondía?).

  Capa 2 — LLM-as-judge (scored):
    Un modelo evalúa si la hipótesis generada identifica la causa raíz esperada.
    Score 1-5; se exige ≥ 3. Las respuestas del juez también se cachean en
    .langchain_eval_cache.db, por lo que no generan costo en re-ejecuciones.

Run: make evals
"""

import functools
import json
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from controllers.analyze_incident_controller import execute
from schemas.incident import IncidentDiagnosis

_DATASET_PATH = Path(__file__).parent.parent / "fixtures" / "eval_dataset.json"
_DATASET: list[dict] = json.loads(_DATASET_PATH.read_text(encoding="utf-8"))

_NORMAL_CASES = [c for c in _DATASET if c["category"] == "normal"]
_EDGE_CASES = [c for c in _DATASET if c["category"] == "edge_case"]
_ALL_CASES = _DATASET


def _case_id(case: dict) -> str:
    return case["id"]


# ---------------------------------------------------------------------------
# LLM-as-judge
# ---------------------------------------------------------------------------

class _HypothesisScore(BaseModel):
    score: int = Field(ge=1, le=5, description="Puntuación de 1 a 5")
    reasoning: str = Field(description="Razonamiento breve (1-2 oraciones en español)")


_JUDGE_SYSTEM = """\
Eres un evaluador experto de diagnósticos de incidentes de software.
Tu tarea es comparar la hipótesis generada por un agente de IA con la hipótesis esperada (ground truth)
y asignar una puntuación numérica.

Escala de puntuación:
5 — Causa raíz correcta, razonamiento preciso y completo
4 — Causa raíz correcta con pequeñas omisiones o imprecisiones menores
3 — Dirección correcta pero faltan detalles clave de la causa raíz
2 — Parcialmente relacionada pero la causa raíz principal es incorrecta o ausente
1 — Causa raíz incorrecta o diagnóstico completamente fuera de tema

Importante: para edge cases con incertidumbre genuina, una hipótesis que expresa
correctamente la falta de certeza y solicita más información puede ser tan buena
como una hipótesis específica."""

_JUDGE_USER = """\
Hipótesis esperada (ground truth):
{ground_truth}

Hipótesis generada por el agente:
{generated}

Devolvé score (1-5) y reasoning en español (1-2 oraciones)."""

# Fijo e independiente de settings.model_name/model_provider — el juez NO debe ser
# el mismo modelo que el agente bajo prueba. Usar el mismo modelo para generar y
# juzgar introduce self-enhancement bias (un LLM tiende a calificar mejor las
# respuestas de su propia familia) y confunde "el agente mejoró" con "el juez
# cambió" al comparar resultados entre distintos MODEL_NAME configurados.
_JUDGE_MODEL_NAME = "gpt-4o"
_JUDGE_MODEL_PROVIDER = "openai"


@functools.lru_cache(maxsize=1)
def _judge_model():
    from langchain.chat_models import init_chat_model

    return init_chat_model(
        model=_JUDGE_MODEL_NAME,
        model_provider=_JUDGE_MODEL_PROVIDER,
        temperature=0,
    ).with_structured_output(_HypothesisScore)


def _score_hypothesis(generated: str | None, ground_truth: str) -> _HypothesisScore:
    if not generated or not generated.strip():
        return _HypothesisScore(score=1, reasoning="El agente no generó hipótesis.")
    return _judge_model().invoke([
        SystemMessage(content=_JUDGE_SYSTEM),
        HumanMessage(content=_JUDGE_USER.format(
            ground_truth=ground_truth,
            generated=generated,
        )),
    ])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _hypothesis_contains_keyword(result: IncidentDiagnosis, keywords: list[str]) -> bool:
    text = " ".join(filter(None, [
        result.hypothesis or "",
        result.summary or "",
        result.evidence or "",
    ])).lower()
    return any(kw.lower() in text for kw in keywords)


def _missing_sources(result: IncidentDiagnosis, required: list[str]) -> list[str]:
    found = {s.source for s in result.sources_used}
    return [src for src in required if src not in found]


# ---------------------------------------------------------------------------
# Capa 1 — Assertions determinísticas: incidentes normales
# ---------------------------------------------------------------------------

@pytest.mark.evals
@pytest.mark.parametrize("case", _NORMAL_CASES, ids=[_case_id(c) for c in _NORMAL_CASES])
def test_normal_severity(case: dict, vector_store_with_latency_runbook) -> None:
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    exp = case["expected"]
    assert result.severity in exp["severity"], (
        f"[{case['id']}] severity='{result.severity}' fuera del rango {exp['severity']}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("case", _NORMAL_CASES, ids=[_case_id(c) for c in _NORMAL_CASES])
def test_normal_confidence(case: dict, vector_store_with_latency_runbook) -> None:
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    exp = case["expected"]
    assert result.confidence_level in exp["confidence_level"], (
        f"[{case['id']}] confidence='{result.confidence_level}' fuera del rango {exp['confidence_level']}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("case", _NORMAL_CASES, ids=[_case_id(c) for c in _NORMAL_CASES])
def test_normal_required_sources(case: dict, vector_store_with_latency_runbook) -> None:
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    missing = _missing_sources(result, case["expected"]["required_sources"])
    assert not missing, (
        f"[{case['id']}] Fuentes no consultadas: {missing}. "
        f"Encontradas: {[s.source for s in result.sources_used]}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("case", _NORMAL_CASES, ids=[_case_id(c) for c in _NORMAL_CASES])
def test_normal_has_actions(case: dict, vector_store_with_latency_runbook) -> None:
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    assert len(result.actions_recommended) >= case["expected"]["min_actions"], (
        f"[{case['id']}] Se esperaban ≥{case['expected']['min_actions']} acciones. "
        f"Got: {result.actions_recommended}"
    )


# ---------------------------------------------------------------------------
# Capa 1 — Assertions determinísticas: edge cases
# ---------------------------------------------------------------------------

@pytest.mark.evals
@pytest.mark.parametrize("case", _EDGE_CASES, ids=[_case_id(c) for c in _EDGE_CASES])
def test_edge_confidence_reflects_uncertainty(
    case: dict, vector_store_with_latency_runbook
) -> None:
    """Edge cases con incertidumbre genuina no deben producir alta confianza artificialmente."""
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    exp = case["expected"]
    assert result.confidence_level in exp["confidence_level"], (
        f"[{case['id']}] confidence='{result.confidence_level}' inapropiado. "
        f"Esperado: {exp['confidence_level']}"
    )


@pytest.mark.evals
@pytest.mark.parametrize("case", _EDGE_CASES, ids=[_case_id(c) for c in _EDGE_CASES])
def test_edge_open_questions_when_uncertain(
    case: dict, vector_store_with_latency_runbook
) -> None:
    """Edge cases con ambigüedad deben generar open_questions para el operador."""
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    min_oq = case["expected"].get("min_open_questions", 0)
    if min_oq > 0:
        assert len(result.open_questions) >= min_oq, (
            f"[{case['id']}] Se esperaban ≥{min_oq} open_questions. "
            f"Got {len(result.open_questions)}: {result.open_questions}"
        )


@pytest.mark.evals
@pytest.mark.parametrize("case", _EDGE_CASES, ids=[_case_id(c) for c in _EDGE_CASES])
def test_edge_produces_valid_schema(
    case: dict, vector_store_with_latency_runbook
) -> None:
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)
    assert result.severity in ("low", "medium", "high", "critical")
    assert result.confidence_level in ("low", "medium", "high")
    assert result.hypothesis is not None and len(result.hypothesis.strip()) > 0, (
        f"[{case['id']}] hypothesis vacía para edge case"
    )


# ---------------------------------------------------------------------------
# Capa 2 — LLM-as-judge: scoring semántico contra ground truth (todos los casos)
# ---------------------------------------------------------------------------

@pytest.mark.evals
@pytest.mark.parametrize("case", _ALL_CASES, ids=[_case_id(c) for c in _ALL_CASES])
def test_hypothesis_score(case: dict, vector_store_with_latency_runbook) -> None:
    """
    El juez LLM evalúa si la hipótesis generada identifica la causa raíz esperada.

    Score mínimo aceptable: 3/5 (dirección correcta aunque falten detalles).
    Un score < 3 indica que el agente diagnosticó un problema diferente al esperado
    o no pudo producir una hipótesis coherente.

    Las respuestas del juez se cachean en .langchain_eval_cache.db para no generar
    costo adicional en re-ejecuciones con el mismo input.
    """
    result = execute(
        incident=case["incident"],
        platform=case["platform"],
        vector_store=vector_store_with_latency_runbook,
    )
    assert isinstance(result, IncidentDiagnosis)

    ground_truth = case["expected"]["ground_truth_hypothesis"]
    judgment = _score_hypothesis(result.hypothesis, ground_truth)

    assert judgment.score >= 3, (
        f"[{case['id']}] Judge score {judgment.score}/5 — por debajo del umbral mínimo (3).\n"
        f"  Reasoning: {judgment.reasoning}\n"
        f"  Hypothesis generada: {result.hypothesis}\n"
        f"  Ground truth:        {ground_truth}"
    )
