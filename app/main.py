import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.routes.auth import router as auth_router
from app.routes.career import router as career_router
from app.routes.documents import router as documents_router
from app.routes.nexus import router as nexus_router
from app.routes.progress import router as progress_router
from app.routes.roadmap import router as roadmap_router
from app.services.database import check_db_health, init_db
from app.services.llm import LLMConfigurationError


def get_allowed_origins() -> list[str]:
    cors_origins_env = os.getenv("CORS_ORIGINS", "*").strip()
    if cors_origins_env == "*" or not cors_origins_env:
        return ["*"]
    return [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]


def create_app() -> FastAPI:
    application = FastAPI(title="NEXUS AI")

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

    @application.get("/")
    def root():
        return {"message": "NEXUS AI is running"}

    @application.get("/health")
    def health_check():
        db_ok = check_db_health()
        llm_configured = bool(
            (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
        )
        tavily_configured = bool((os.getenv("TAVILY_API_KEY") or "").strip())
        payload = {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "error",
            "llm_configured": llm_configured,
            "tavily_configured": tavily_configured,
        }
        if not db_ok:
            return JSONResponse(status_code=503, content=payload)
        return payload

    return application


app = create_app()
