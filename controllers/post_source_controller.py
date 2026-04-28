from pathlib import Path
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma


def execute(vector_store: Chroma) -> str:
    loader = TextLoader(
        str(Path(__file__).parent.parent / "mocks" / "runbooks" / "runbook_001.txt"),
        encoding="utf-8",
    )
    runbook = loader.load()
    splits = RecursiveCharacterTextSplitter(
        chunk_size=500, chunk_overlap=50
    ).split_documents(runbook)
    vector_store.add_documents(documents=splits)
    return "Runbooks indexados correctamente."
