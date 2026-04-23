from typing import List, Optional
from pydantic import BaseModel, Field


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


class OpenQuestion(BaseModel):
    question: Optional[str] = Field(
        None, description="Pregunta abierta sobre el incidente"
    )
    rationale: Optional[str] = Field(
        None, description="Razonamiento detrás de la pregunta abierta"
    )


class IncidentDiagnosis(BaseModel):
    """Resultado estructurado del análisis de un incidente."""

    severity: str = Field(description="Nivel de gravedad del incidente")
    confidence_level: str = Field(
        description="Nivel de confianza en las hipótesis del incidente"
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
    sources_used: str = Field(
        description="Fuentes de información utilizadas para el análisis"
    )
    open_questions: List[OpenQuestion]


class AnalyzeIncidentRequest(BaseModel):
    incident: str = Field(
        description="Descripción del incidente, ticket, logs u otra fuente"
    )
    platform: str = Field(
        default="paperclip",
        description="Plataforma sobre la que se analiza el incidente",
    )
