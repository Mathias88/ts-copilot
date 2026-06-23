import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from langchain_chroma import Chroma

from config.chroma import get_vector_store
from config.settings import settings
from controllers.analyze_incident_controller import (
    execute as analyze_incident_controller,
)
from monitoring.cost_tracker import CostTracker
from schemas.incident import AnalyzeIncidentRequest, IncidentDiagnosis

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/incident", tags=["incident"])


@router.post("/analyze", response_model=IncidentDiagnosis)
def analyze(
    request: AnalyzeIncidentRequest,
    vector_store: Chroma = Depends(get_vector_store),
) -> IncidentDiagnosis:
    tracker = CostTracker()
    start = time.perf_counter()

    try:
        result = analyze_incident_controller(
            incident=request.incident,
            platform=request.platform,
            vector_store=vector_store,
            callbacks=[tracker],
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error interno al analizar el incidente: {e}")

    elapsed = time.perf_counter() - start
    total_tokens = tracker.total_input_tokens + tracker.total_output_tokens
    if total_tokens > settings.max_tokens_per_request:
        logger.warning(
            "Token budget exceeded | platform=%s | total_tokens=%d | limit=%d",
            request.platform, total_tokens, settings.max_tokens_per_request,
        )
    tracker.log_summary(request.platform, elapsed)
    return result
