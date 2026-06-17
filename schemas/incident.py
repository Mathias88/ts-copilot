from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

SourceType = Literal["logs", "code", "monitoring", "runbook", "database", "otro"]
SeverityLevel = Literal["low", "medium", "high", "critical"]
ConfidenceLevel = Literal["low", "medium", "high"]

_SOURCE_MAP = {
    "log": "logs",
    "logs": "logs",
    "code": "code",
    "monitor": "monitoring",
    "monitoring": "monitoring",
    "runbook": "runbook",
    "rb": "runbook",
    "database": "database",
    "db": "database",
    "otro": "otro",
    "other": "otro",
    "others": "otro",
}

_SEVERITY_MAP = {
    "baja": "low",
    "media": "medium",
    "alta": "high",
    "critica": "critical",
    "crítica": "critical",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "critical": "critical",
}

_CONFIDENCE_MAP = {
    "baja": "low",
    "media": "medium",
    "alta": "high",
    "low": "low",
    "medium": "medium",
    "high": "high",
}


def _normalize(value: str, mapping: dict[str, str]) -> str:
    v = value.lower().strip()
    if v in mapping:
        return mapping[v]
    for key, mapped in mapping.items():
        if key in v:
            return mapped
    return v


class ActionsRecommended(BaseModel):
    action: str = Field(description="Acción recomendada para mitigar el incidente")
    rationale: Optional[str] = Field(
        None, description="Razonamiento detrás de la acción recomendada"
    )


class ServicesAffected(BaseModel):
    service: Optional[str] = Field(
        None, description="Servicio potencialmente afectado por el incidente"
    )
    rationale: Optional[str] = Field(
        None,
        description="Razonamiento detrás de la identificación del servicio afectado",
    )


class SourceUsed(BaseModel):
    source: SourceType = Field(
        description="Fuente de información utilizada. Valor exacto requerido: logs, code, monitoring, runbook, database, otro"
    )
    matched_section: str = Field(
        description=(
            "Título, ID o fragmento corto que identifica la sección específica de la fuente utilizada. "
            "Ejemplos: 'INC-2025-012: heartbeat-runs filter bug', "
            "'POST /loans — required body param: loan_amount', "
            "'Error 422 — missing required fields'. "
            "Debe ser suficientemente específico para localizar la sección sin ambigüedad."
        )
    )
    relevance_score: float = Field(
        description="Puntuación de relevancia de la fuente (0.0 a 1.0) respecto a las hipótesis planteadas."
    )

    @field_validator("source", mode="before")
    @classmethod
    def normalize_source(cls, v: str) -> str:
        return _normalize(v, _SOURCE_MAP)


class OpenQuestion(BaseModel):
    question: Optional[str] = Field(
        None, description="Pregunta abierta sobre el incidente"
    )
    rationale: Optional[str] = Field(
        None, description="Razonamiento detrás de la pregunta abierta"
    )


class IncidentDiagnosis(BaseModel):
    """Resultado estructurado del análisis de un incidente."""

    severity: SeverityLevel = Field(
        description="Nivel de gravedad. Valor exacto requerido: low, medium, high, critical"
    )
    confidence_level: ConfidenceLevel = Field(
        description="Nivel de confianza en las hipótesis. Valor exacto requerido: low, medium, high"
    )
    type: Optional[str] = Field(None, description="Tipo de incidente")
    summary: Optional[str] = Field(None, description="Resumen del incidente")
    evidence: Optional[str] = Field(
        None, description="Evidencias encontradas que respaldan el análisis"
    )
    hypothesis: Optional[str] = Field(
        None, description="Hipótesis sobre la causa del incidente"
    )
    secondary_hypothesis: Optional[str] = Field(
        None, description="Hipótesis secundarias sobre la causa del incidente"
    )
    actions_recommended: List[ActionsRecommended]
    services_affected: List[ServicesAffected]
    sources_used: List[SourceUsed]
    open_questions: List[OpenQuestion]

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, v: str) -> str:
        return _normalize(v, _SEVERITY_MAP)

    @field_validator("confidence_level", mode="before")
    @classmethod
    def normalize_confidence_level(cls, v: str) -> str:
        return _normalize(v, _CONFIDENCE_MAP)


class AnalyzeIncidentRequest(BaseModel):
    incident: str = Field(
        description="Descripción del incidente, ticket, logs u otra fuente",
        min_length=10,
    )
    platform: str = Field(
        default="paperclip",
        description="Plataforma sobre la que se analiza el incidente",
    )
