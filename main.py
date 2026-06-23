from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from contextlib import asynccontextmanager
from fastapi import FastAPI
from routers import incident, source
from config.chroma import get_vector_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_vector_store()  # precalienta el singleton (embeddings + PersistentClient) en el boot
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(incident.router)
app.include_router(source.router)
