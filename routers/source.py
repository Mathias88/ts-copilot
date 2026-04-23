from fastapi import APIRouter, Depends
from langchain_chroma import Chroma
from controllers.source_controller import store as store_controller
from config.chroma import get_vector_store

router = APIRouter(prefix="/sources", tags=["source"])


@router.post("/")
def store(vector_store: Chroma = Depends(get_vector_store)) -> str:
    return store_controller(vector_store)
