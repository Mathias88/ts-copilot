from fastapi import APIRouter, Depends
from langchain_chroma import Chroma
from schemas.incident import AnalyzeIncidentRequest, IncidentDiagnosis
from controllers.analyze_incident_controller import (
    execute as analyze_incident_controller,
)
from config.chroma import get_vector_store


router = APIRouter(prefix="/incident", tags=["incident"])


@router.post("/analyze", response_model=IncidentDiagnosis)
def analyze(
    request: AnalyzeIncidentRequest,
    vector_store: Chroma = Depends(get_vector_store),
) -> IncidentDiagnosis:
    return analyze_incident_controller(
        incident=request.incident,
        platform=request.platform,
        vector_store=vector_store,
    )
