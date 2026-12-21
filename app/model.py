"""Инференс модели. Пока заглушка: заменить на загрузку модели из settings.model_path."""

from app.schemas import ForwardRequest

MODEL_VERSION = "stub"


def predict(features: ForwardRequest) -> float:
    """Возвращает оценку uplift для клиента. Заглушка — фиксированное значение."""
    return 0.0
