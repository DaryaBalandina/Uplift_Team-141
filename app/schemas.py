from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InfoResponse(BaseModel):
    name: str
    description: str
    model: str


class HealthResponse(BaseModel):
    status: str


class ForwardRequest(BaseModel):
    """Признаки клиента X5 RetailHero (FEATURE_COLS из ноутбука бейзлайна)."""

    client_id: str | None = Field(default=None, max_length=64)  # как String(64) в БД
    age: int
    gender: str
    issue_days: int
    recency_days: float
    n_receipts: int
    purchase_sum: float
    avg_receipt: float
    regular_points_received: float
    express_points_received: float
    regular_points_spent: float
    express_points_spent: float
    activity_share_30d: float


class PredictionOut(BaseModel):
    """Ответ POST /forward и запись истории предсказаний."""

    model_config = ConfigDict(from_attributes=True)  # читать поля из ORM-объекта

    id: int
    created_at: datetime
    client_id: str | None
    uplift: float
    recommend_treatment: bool
    model_version: str
