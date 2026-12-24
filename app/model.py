"""Инференс X5 с проверкой доверенного артефакта до десериализации."""

import hashlib
import logging
import math
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import joblib
import pandas as pd

from app.config import settings
from app.schemas import ForwardRequest

MODEL_VERSION = "89436c74299c0ef06e6b8190accf0ddbc56b32828e82790d44458633a96af359"
logger = logging.getLogger(__name__)


class ModelError(Exception):
    """Модель недоступна или не смогла вернуть корректный прогноз."""


@lru_cache(maxsize=1)
def load_model(path: str):
    try:
        raw = Path(path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != MODEL_VERSION:
            raise ValueError("Неизвестный артефакт")
        bundle = joblib.load(BytesIO(raw))
        columns = bundle["feature_columns"]
        if list(columns) != [k for k in ForwardRequest.model_fields if k != "client_id"]:
            raise ValueError("Схема признаков не соответствует модели")
        return bundle["model"], bundle["imputer"], columns
    except Exception as exc:
        logger.exception("Ошибка загрузки модели")
        raise ModelError from exc


def predict(features: ForwardRequest) -> float:
    model, imputer, columns = load_model(settings.model_path)
    try:
        frame = pd.DataFrame([features.model_dump(exclude={"client_id"})], columns=columns)
        frame["gender"] = frame["gender"].astype("category")
        nullable = ["age", "redeem_days"]
        frame[nullable] = imputer.transform(frame[nullable].astype(float))
        score = float(model.predict(frame)[0])
        if not math.isfinite(score):
            raise ValueError("Некорректный результат инференса")
        return score
    except Exception as exc:
        logger.error("Ошибка инференса (%s)", type(exc).__name__)
        raise ModelError from exc
