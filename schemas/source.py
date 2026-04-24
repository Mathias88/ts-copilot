from pydantic import BaseModel, Field
from typing import List
from schemas.incident import SourceUsed


class Source(BaseModel):
    name: str = Field(description="Nombre de la fuente de información")
    type: SourceUsed


class SourceList(BaseModel):
    sources: List[Source] = Field(description="Lista de fuentes de información")
