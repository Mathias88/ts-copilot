from fastapi import APIRouter
from controllers.incident_controller import analyze_incident
from schemas.incident import AnalyzeIncidentRequest, IncidentDiagnosis

router = APIRouter(prefix="/incident", tags=["incident"])


@router.post("/analyze", response_model=IncidentDiagnosis)
def analyze(request: AnalyzeIncidentRequest) -> IncidentDiagnosis:
    return analyze_incident(incident=request.incident, platform=request.platform)
