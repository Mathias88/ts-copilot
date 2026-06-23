from functools import lru_cache
from pathlib import Path
import chromadb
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


@lru_cache(maxsize=1)
def get_vector_store() -> Chroma:
    """Singleton compartido por toda la app — evita reabrir el PersistentClient por request."""
    return create_vector_store()
