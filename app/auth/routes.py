from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.schemas import Credentials, ErrorResponse, TokenResponse, UserResponse
from app.auth.passwords import hash_password, verify_password
from app.auth.security import create_access_token
from app.db.models import User
from app.db.session import DbSession

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(credentials: Credentials, db: DbSession) -> UserResponse:
    password = hash_password(
        credentials.password.get_secret_value()
    )
    user = User(
        username=credentials.username,
        password=password,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already registered",
        ) from None
    return UserResponse(username=user.username, created_at=user.created_at)


@router.post(
    "/token",
    response_model=TokenResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {
            "model": ErrorResponse,
            "description": "Incorrect username or password",
            "headers": {
                "WWW-Authenticate": {
                    "description": "Authentication scheme",
                    "schema": {"type": "string"},
                }
            },
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "JWT authentication is not configured",
        },
    },
)
def issue_token(credentials: Credentials, db: DbSession) -> TokenResponse:
    user = db.scalar(
        select(User).where(User.username == credentials.username)
    )
    if user is None or not verify_password(
        credentials.password.get_secret_value(),
        user.password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token, expires_in = create_access_token(user.username)
    return TokenResponse(access_token=access_token, expires_in=expires_in)
