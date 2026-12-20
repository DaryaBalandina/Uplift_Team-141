from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.dependencies import CurrentUser

router = APIRouter(prefix="/experiments", tags=["experiments"])


class ExperimentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    model_name: str = Field(min_length=1, max_length=100)
    dataset_version: str = Field(min_length=1, max_length=100)


class ExperimentResponse(ExperimentCreate):
    id: str
    owner: str
    status: str
    created_at: datetime


class ExperimentDeleteResponse(BaseModel):
    status: str
    id: str


_experiments: dict[str, ExperimentResponse] = {}
_experiments_lock = RLock()


@router.post(
    "/create_experiment",
    response_model=ExperimentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_experiment(
    request: ExperimentCreate,
    current_user: CurrentUser,
) -> ExperimentResponse:
    experiment = ExperimentResponse(
        **request.model_dump(),
        id=str(uuid4()),
        owner=current_user.username,
        status="created",
        created_at=datetime.now(timezone.utc),
    )
    with _experiments_lock:
        _experiments[experiment.id] = experiment
    return experiment


@router.get("/list_experiments", response_model=list[ExperimentResponse])
def list_experiments(current_user: CurrentUser) -> list[ExperimentResponse]:
    with _experiments_lock:
        return [
            experiment
            for experiment in _experiments.values()
            if experiment.owner == current_user.username
        ]


@router.delete(
    "/{experiment_id}",
    response_model=ExperimentDeleteResponse,
    status_code=status.HTTP_200_OK,
)
def delete_experiment(
    experiment_id: str,
    current_user: CurrentUser,
) -> ExperimentDeleteResponse:
    with _experiments_lock:
        experiment = _experiments.get(experiment_id)
        if experiment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Experiment not found",
            )
        if experiment.owner != current_user.username:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only delete your own experiments",
            )
        del _experiments[experiment_id]
    return ExperimentDeleteResponse(status="success_delete", id=experiment_id)


def clear_experiments() -> None:
    """Clear volatile experiment data; intended for tests."""
    with _experiments_lock:
        _experiments.clear()
