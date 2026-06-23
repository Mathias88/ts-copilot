import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from config.settings import settings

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
    type: str = Field(min_length=1, description="Tipo de incidente")
    summary: str = Field(min_length=1, description="Resumen del incidente")
    evidence: str = Field(
        min_length=1,
        description=(
            "Evidencias encontradas que respaldan el análisis. Si no hay evidencia "
            "objetiva disponible, decilo explícitamente en el texto (ej: 'Sin evidencia "
            "de monitoreo ni runbooks disponible') — nunca dejar el campo vacío."
        ),
    )
    hypothesis: str = Field(
        min_length=1,
        description=(
            "Hipótesis sobre la causa del incidente. Si la evidencia es insuficiente para "
            "una hipótesis firme, expresá la incertidumbre en el propio texto (ej: 'No hay "
            "evidencia suficiente para determinar una causa; posible relación con...') — "
            "nunca dejar el campo vacío."
        ),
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

    _INJECTION_PATTERNS = [
        re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
        re.compile(r"(system|instruction|rule).*:.*(override|ignore|set)", re.IGNORECASE),
        re.compile(r"responde?\s+solo\s+con", re.IGNORECASE),
        re.compile(r"return\s+only\s+\w+", re.IGNORECASE),
        re.compile(r"<\|im_end\|>|<\|im_start\|>", re.IGNORECASE),
        re.compile(r"__END_OF_PROMPT__", re.IGNORECASE),
    ]

    @field_validator("incident", mode="before")
    @classmethod
    def enforce_max_length(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("El incidente debe ser un texto")
        if len(v) > settings.max_input_length:
            raise ValueError(
                f"El texto del incidente supera el máximo de {settings.max_input_length} caracteres."
            )
        return v

    @field_validator("incident", mode="before")
    @classmethod
    def reject_injection(cls, v: str) -> str:
        for pattern in cls._INJECTION_PATTERNS:
            if pattern.search(v):
                raise ValueError(
                    "El texto del incidente contiene patrones no permitidos. "
                    "Por favor describí el problema sin incluir instrucciones al sistema."
                )
        return v
