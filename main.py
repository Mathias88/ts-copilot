from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from contextlib import asynccontextmanager
from fastapi import FastAPI
from routers import incident, source
from config.chroma import create_vector_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.vector_store = create_vector_store()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(incident.router)
app.include_router(source.router)
