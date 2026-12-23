from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.auth.routes import router as auth_router
from app.experiments import router as experiments_router
from app.model import ModelError
from app.routes import router

app = FastAPI(
    title="Uplift Service",
    description="Сервис uplift-моделирования. Team 141.",
    version="0.1.0",
)
app.include_router(router)
app.include_router(auth_router)
app.include_router(experiments_router)


@app.exception_handler(ModelError)
async def model_error(request: Request, exc: ModelError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Модель недоступна"})
