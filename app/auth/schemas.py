from datetime import datetime
from pydantic import BaseModel, Field, SecretStr


class Credentials(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_.-]+$",
    )
    password: SecretStr = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    username: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ErrorResponse(BaseModel):
    detail: str
