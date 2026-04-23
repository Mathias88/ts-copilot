from fastapi import FastAPI
from routers import incident

app = FastAPI()

app.include_router(incident.router)
