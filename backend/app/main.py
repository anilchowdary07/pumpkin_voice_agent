import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    analytics_routes,
    auth_routes,
    business_routes,
    call_routes,
    customer_routes,
    demo_routes,
    telephony_routes,
)
from app.config import get_settings
from app.database import init_db
from app.workers.job_runner import worker_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(worker_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        await worker_task


settings = get_settings()

app = FastAPI(
    title="VaaniDesk AI — India Business Voice Agent Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(business_routes.router)
app.include_router(customer_routes.router)
app.include_router(call_routes.router)
app.include_router(analytics_routes.router)
app.include_router(telephony_routes.router)
app.include_router(demo_routes.router)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "vaanidesk-backend",
        "region": "IN",
        "gemini_configured": bool(settings.gemini_api_key),
        "default_provider": settings.default_telephony_provider,
    }
