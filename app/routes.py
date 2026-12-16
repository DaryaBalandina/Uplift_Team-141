from fastapi import APIRouter

from app.schemas import HealthResponse, InfoResponse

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
        model="ещё не подключена",
    )


@router.get("/health", response_model=HealthResponse, tags=["service"])
def health() -> HealthResponse:
    """Проверка готовности сервиса."""
    return HealthResponse(status="ok")
