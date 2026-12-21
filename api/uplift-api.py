from fastapi import FastAPI, Depends, Query, Response, HTTPException
from pydantic import BaseModel, ConfigDict

from functools import lru_cache
from pathlib import Path
import joblib
import pandas as pd


'''from datetime import datetime
from sqlalchemy.orm import Session
from db import get_db
from repository import delete_history, list_predictions, save_prediction

from auth import require_history_delete'''


app = FastAPI(title="X5 Uplift API")


class InfoResponse(BaseModel):
    project: str
    description: str
    model: str


@app.get("/info", response_model=InfoResponse, summary="Описание сервиса")
def get_info() -> InfoResponse:
    return InfoResponse(
        project="Uplift Service",
        description="Модель оценивает влияние маркетинговой коммуникации на вероятность покупки",
        model="TwoModels с CatBoostClassifier"
    )




class ForwardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: float | None
    gender: str
    issue_days: int
    redeem_days: float | None
    no_redeem: int
    recency_days: float
    n_receipts: int
    purchase_sum: float
    avg_receipt: float
    regular_points_received: float
    express_points_received: float
    regular_points_spent: float
    express_points_spent: float
    activity_share_30d: float


class ForwardResponse(BaseModel):
    uplift_score: float


@lru_cache(maxsize=1)
def load_model():
    path = Path(__file__).with_name("uplift_model.joblib")
    return joblib.load(path)


@app.post("/forward", response_model=ForwardResponse, summary="Прогноз uplift")
def forward(request: ForwardRequest
            #, db: Session = Depends(get_db)
            ) -> ForwardResponse:
    bundle = load_model()

    features = pd.DataFrame(
        [request.model_dump()],
        columns=bundle["feature_columns"],
    )
    features["gender"] = features["gender"].astype("category")

    missing_columns = ["age", "redeem_days"]
    features[missing_columns] = bundle["imputer"].transform(
        features[missing_columns].astype(float)
    )

    score = bundle["model"].predict(features)[0]
    score = float(score)

    #save_prediction(db, uplift_score=score)
    return ForwardResponse(uplift_score=score)


'''
class PredictionRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    uplift_score: float


@app.get("/history", response_model=list[PredictionRecord])
def get_history(
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return list_predictions(db, limit=limit, offset=offset)



@app.delete(
    "/history",
    status_code=204,
    dependencies=[Depends(require_history_delete)],
    responses={
        401: {"description": "Токен отсутствует или недействителен"},
        403: {"description": "Нет права на удаление истории"},
    },
)
def clear_history(db: Session = Depends(get_db)) -> Response:
    delete_history(db)
    return Response(status_code=204)
'''


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse, summary="Готовность сервиса")
def get_health() -> HealthResponse:
    try:
        load_model()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Модель недоступна",
        ) from exc

    return HealthResponse(status="ok")