from fastapi import APIRouter, Depends
from langchain_chroma import Chroma
from controllers.incident_controller import analyze_incident
from schemas.incident import AnalyzeIncidentRequest, IncidentDiagnosis
from config.chroma import get_vector_store

router = APIRouter(prefix="/incident", tags=["incident"])


@router.post("/analyze", response_model=IncidentDiagnosis)
def analyze(
    request: AnalyzeIncidentRequest,
    vector_store: Chroma = Depends(get_vector_store),
) -> IncidentDiagnosis:
    return analyze_incident(
        incident=request.incident,
        platform=request.platform,
        vector_store=vector_store,
    )
