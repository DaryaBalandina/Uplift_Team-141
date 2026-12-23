from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import delete, select

from app import model
from app.auth.dependencies import CurrentUser
from app.db.models import Prediction
from app.db.session import DbSession
from app.schemas import ForwardRequest, HealthResponse, InfoResponse, PredictionOut

router = APIRouter()


@router.get("/info", response_model=InfoResponse, tags=["service"])
def info() -> InfoResponse:
    """Назначение сервиса и используемая модель."""
    return InfoResponse(
        name="Uplift Service",
        description=(
            "Оценивает uplift от SMS-коммуникации для клиента X5 "
            "и рекомендует, отправлять ли воздействие."
        ),
        model="TwoModels (CatBoostClassifier)",
        model_version=model.MODEL_VERSION,
    )


@router.get("/health", response_model=HealthResponse, tags=["service"])
def health() -> HealthResponse:
    """Проверка готовности сервиса."""
    model.load_model(model.settings.model_path)
    return HealthResponse(status="ok")


@router.post("/forward", response_model=PredictionOut, tags=["model"])
def forward(data: ForwardRequest, db: DbSession) -> Prediction:
    """Предсказание uplift по признакам клиента; результат пишется в историю."""
    uplift = model.predict(data)
    prediction = Prediction(
        client_id=data.client_id,
        uplift=uplift,
        recommend_treatment=uplift > 0,  # отправлять SMS, если ожидаем эффект
        model_version=model.MODEL_VERSION,
    )
    db.add(prediction)
    db.commit()
    return prediction


@router.get("/history", response_model=list[PredictionOut], tags=["history"])
def get_history(
    db: DbSession,
    skip: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    client_id: str | None = None,
) -> list[Prediction]:
    """История предсказаний: новые первыми, фильтр и пагинация через query-параметры."""
    stmt = select(Prediction).order_by(Prediction.id.desc()).offset(skip).limit(limit)
    if client_id is not None:
        stmt = stmt.where(Prediction.client_id == client_id)
    return list(db.scalars(stmt))


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT, tags=["history"])
def delete_history(db: DbSession, _user: CurrentUser) -> None:
    """Удаляет всю историю предсказаний. Только с JWT."""
    db.execute(delete(Prediction))
    db.commit()
