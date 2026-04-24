from fastapi import APIRouter, Depends
from langchain_chroma import Chroma
from controllers.post_source_controller import execute as post_store_controller
from controllers.get_sources_controller import execute as get_store_controller
from config.chroma import get_vector_store

router = APIRouter(prefix="/sources", tags=["source"])


@router.post("/")
def store(vector_store: Chroma = Depends(get_vector_store)) -> str:
    return post_store_controller(vector_store)


@router.get("/")
def get_sources() -> list:
    return get_store_controller()
