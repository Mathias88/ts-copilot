from pathlib import Path
import chromadb
from fastapi import Request
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

_PERSIST_DIR = str(Path(__file__).parent.parent / ".chroma")
_COLLECTION_NAME = "incident_runbooks"
_EMBEDDING_MODEL = "text-embedding-3-large"


def create_vector_store() -> Chroma:
    return Chroma(
        client=chromadb.PersistentClient(path=_PERSIST_DIR),
        collection_name=_COLLECTION_NAME,
        embedding_function=OpenAIEmbeddings(model=_EMBEDDING_MODEL),
    )


def get_vector_store(request: Request) -> Chroma:
    return request.app.state.vector_store
