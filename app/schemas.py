from pydantic import BaseModel


class InfoResponse(BaseModel):
    name: str
    description: str
    model: str


class HealthResponse(BaseModel):
    status: str
