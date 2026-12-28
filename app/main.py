from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agents.checkpointer import check_checkpointer_health, reset_checkpointer
from app.core.logging import ObservabilityMiddleware, configure_logging
from app.core.security import RateLimitMiddleware, SecurityHeadersMiddleware
from app.db.config import get_database_url, is_postgres_url
from app.db.session import reset_engine
from app.routes.admin import router as admin_router
from app.routes.auth import router as auth_router
from app.routes.career import router as career_router
from app.routes.documents import router as documents_router
from app.routes.nexus import router as nexus_router
from app.routes.progress import router as progress_router
from app.routes.roadmap import router as roadmap_router
from app.services.database import check_db_health, init_db
from app.services.llm import LLMConfigurationError
from app.storage.base import StorageConfigurationError
from app.storage.factory import get_object_storage


def get_allowed_origins() -> list[str]:
    cors_origins_env = os.getenv("CORS_ORIGINS", "*").strip()
    if cors_origins_env == "*" or not cors_origins_env:
        return ["*"]
    return [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]


@asynccontextmanager
async def _lifespan(application: FastAPI):
    try:
        yield
    finally:
        reset_checkpointer()
        reset_engine()


def create_app() -> FastAPI:
    configure_logging()
    application = FastAPI(title="NEXUS AI", lifespan=_lifespan)

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RateLimitMiddleware)
    application.add_middleware(ObservabilityMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=get_allowed_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    init_db()

    @application.exception_handler(LLMConfigurationError)
    async def llm_config_exception_handler(request: Request, exc: LLMConfigurationError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @application.exception_handler(StorageConfigurationError)
    async def storage_config_exception_handler(request: Request, exc: StorageConfigurationError):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    application.include_router(auth_router)
    application.include_router(
        nexus_router,
        prefix="/nexus",
        tags=["NEXUS Agent"],
    )
    application.include_router(progress_router)
    application.include_router(documents_router)
    application.include_router(career_router)
    application.include_router(roadmap_router)
    application.include_router(admin_router)

    @application.get("/")
    def root():
        return {"message": "NEXUS AI is running"}

    @application.get("/health/live")
    def liveness():
        return {"status": "alive"}

    def _readiness_payload():
        db_ok = check_db_health()
        db_backend = "postgresql" if is_postgres_url(get_database_url()) else "sqlite"

        storage_ok = False
        storage_provider = "unconfigured"
        try:
            storage = get_object_storage()
            storage_provider = storage.provider_name
            storage_ok = storage.health_check()
        except Exception:
            storage_ok = False

        llm_configured = bool(
            (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
        )
        tavily_configured = bool((os.getenv("TAVILY_API_KEY") or "").strip())
        cp_health = check_checkpointer_health()

        ready = db_ok and storage_ok and cp_health["healthy"]
        payload = {
            "status": "ok" if ready else "degraded",
            "database": "connected" if db_ok else "error",
            "database_backend": db_backend,
            "storage": "connected" if storage_ok else "error",
            "storage_provider": storage_provider,
            "checkpointer": cp_health["backend"],
            "checkpointer_healthy": cp_health["healthy"],
            "llm_configured": llm_configured,
            "tavily_configured": tavily_configured,
        }
        return ready, payload

    @application.get("/health")
    def health_check():
        ready, payload = _readiness_payload()
        if not ready:
            return JSONResponse(status_code=503, content=payload)
        return payload

    @application.get("/health/ready")
    def readiness():
        ready, payload = _readiness_payload()
        if not ready:
            return JSONResponse(status_code=503, content=payload)
        return payload

    return application


app = create_app()
