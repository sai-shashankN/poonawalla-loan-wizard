from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.routes import admin, analytics, application, finguard, form, progress, session, video
from src.config.settings import get_settings
from src.models.database import initialize_database, verify_database_schema
from src.services.provider_factory import describe_provider_modes


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.stdlib.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


configure_logging()
logger = structlog.get_logger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = PROJECT_ROOT / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    await initialize_database(settings.DATABASE_URL)
    schema_status = await verify_database_schema(settings.DATABASE_URL)
    if not schema_status["initialized"]:
        logger.error("database_schema_invalid", **schema_status)
        raise RuntimeError("Database schema verification failed during startup.")
    provider_modes = describe_provider_modes(settings)
    app.state.provider_modes = provider_modes
    logger.info("database_initialized", database_url=settings.DATABASE_URL, schema_status=schema_status)
    logger.info("provider_modes_initialized", providers=provider_modes)
    yield


app = FastAPI(
    title="PS3 Video Call Onboarding",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(admin.router)
app.include_router(analytics.router)
app.include_router(session.router)
app.include_router(video.router)
app.include_router(application.router)
app.include_router(form.router)
app.include_router(progress.router)
app.include_router(finguard.router)


@app.get("/", include_in_schema=False)
async def root() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    schema_status = await verify_database_schema(settings.DATABASE_URL)
    provider_modes = describe_provider_modes(settings)
    request.app.state.provider_modes = provider_modes
    service_status = "ok" if schema_status["initialized"] else "degraded"
    return {
        "service": "ps3-video-call-onboarding",
        "status": service_status,
        "database": schema_status,
        "providers": provider_modes,
    }


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": detail.get("code", "http_error"),
                "message": detail.get("message", str(exc.detail)),
                "details": detail.get("details", {}),
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_exception", error=str(exc))
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_server_error",
                "message": "Unexpected server error.",
                "details": {},
            }
        },
    )
