from pathlib import Path
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma

_ALLOWED_DIR = (Path(__file__).parent.parent / "mocks" / "runbooks").resolve()
_RUNBOOK_PATH = _ALLOWED_DIR / "runbook_001.txt"


def _resolve_source(source: str | None) -> Path:
    if source is None:
        return _RUNBOOK_PATH
    # Accept only a bare filename — strip any path components to prevent traversal
    candidate = (_ALLOWED_DIR / Path(source).name).resolve()
    if not candidate.is_relative_to(_ALLOWED_DIR) or not candidate.is_file():
        raise ValueError(
            f"Fuente no válida: '{source}'. Solo se permiten archivos dentro de mocks/runbooks/."
        )
    return candidate


def execute(vector_store: Chroma, source: str | None = None) -> str:
    resolved = _resolve_source(source)
    source_str = str(resolved)
    existing = vector_store.get(where={"source": source_str})
    if existing["ids"]:
        vector_store.delete(ids=existing["ids"])

    loader = TextLoader(source_str, encoding="utf-8")
    splits = RecursiveCharacterTextSplitter(
        chunk_size=500, chunk_overlap=50
    ).split_documents(loader.load())
    vector_store.add_documents(documents=splits)
    return "Runbooks indexados correctamente."
