from pydantic import BaseModel, Field
from typing import Optional


class IndexSourceRequest(BaseModel):
    source: Optional[str] = Field(
        default=None,
        description="Nombre del archivo a indexar desde mocks/runbooks/. Si no se especifica, se usa runbook_001.txt",
    )
