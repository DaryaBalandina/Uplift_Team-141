from typing import Annotated

from fastapi import APIRouter, Query, status, HTTPException
from sqlalchemy import delete, select

from app import model
from app.auth.dependencies import CurrentUser
from app.db.models import Prediction
from app.db.session import DbSession
from app.schemas import ForwardRequest, HealthResponse, InfoResponse, PredictionOut, PredictionDeleteResponse, ErrorResponse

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
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    client_id: str | None = None,
) -> list[Prediction]:
    """История предсказаний: новые первыми, фильтр и пагинация через query-параметры."""
    stmt = select(Prediction).order_by(Prediction.id.desc()).offset(offset).limit(limit)
    if client_id is not None:
        stmt = stmt.where(Prediction.client_id == client_id)
    return list(db.scalars(stmt))


@router.delete(
        "/history", 
        response_model=PredictionDeleteResponse, 
        status_code=status.HTTP_200_OK, 
        tags=["history"]
)
def delete_history(db: DbSession, _user: CurrentUser) -> PredictionDeleteResponse:
    """Удаляет всю историю предсказаний. Только с JWT."""
    db.execute(delete(Prediction))
    db.commit()
    return PredictionDeleteResponse(status="success delete history", id=None, deleted_by=_user.username)
    



@router.delete(
    "/history/{experiment_id}",
    response_model=PredictionDeleteResponse,
    status_code=status.HTTP_200_OK,
    tags=["history"],
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Prediction with given id not found",
        },
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Invalid token or expired",
        },
    },
)
def delete_prediction(
    experiment_id: int,
    db: DbSession,
    _user: CurrentUser,
) -> PredictionDeleteResponse:
    """Удаляет одну запись истории предсказаний по id. Только для авторизованных пользователей."""
    prediction = db.get(Prediction, experiment_id)
    if prediction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Prediction with id={experiment_id} not found",
        )

    db.delete(prediction)
    db.commit()

    return PredictionDeleteResponse(status="success delete experiment", id=experiment_id, deleted_by=_user.username)
