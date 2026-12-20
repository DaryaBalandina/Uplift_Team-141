from fastapi import FastAPI

from app.auth.routes import router as auth_router
from app.experiments import router as experiments_router
from app.routes import router

app = FastAPI(
    title="Uplift Service",
    description="Сервис uplift-моделирования. Team 141.",
    version="0.1.0",
)
app.include_router(router)
app.include_router(auth_router)
app.include_router(experiments_router)
