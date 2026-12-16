from fastapi import FastAPI

from app.routes import router

app = FastAPI(
    title="Uplift Service",
    description="Сервис uplift-моделирования. Team 141.",
    version="0.1.0",
)
app.include_router(router)
