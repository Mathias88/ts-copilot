from fastapi import APIRouter, Depends, HTTPException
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
    try:
        return analyze_incident_controller(
            incident=request.incident,
            platform=request.platform,
            vector_store=vector_store,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error interno al analizar el incidente: {e}")
