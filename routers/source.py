from fastapi import APIRouter, Body, Depends, HTTPException
from langchain_chroma import Chroma
from controllers.post_source_controller import execute as post_store_controller
from config.chroma import get_vector_store
from schemas.source import IndexSourceRequest

router = APIRouter(prefix="/sources", tags=["source"])


@router.post("/")
def store(
    request: IndexSourceRequest = Body(default_factory=IndexSourceRequest),
    vector_store: Chroma = Depends(get_vector_store),
) -> str:
    try:
        return post_store_controller(vector_store, source=request.source)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
