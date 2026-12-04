"""FastAPI application entry point for VerifiVoice."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.dependencies import get_audit_service
from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.logging_config import configure_logging, get_logger
from app.database.session import SessionLocal, init_db
from app.services.policy_service import sync_default_policies


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema, policy defaults, and detection engine at startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = get_logger("main")
    init_db()
    with SessionLocal() as db:
        sync_default_policies(db)
    get_audit_service()
    logger.info("VerifiVoice started (env=%s, version=%s)", settings.app_env, settings.app_version)
    yield
    logger.info("VerifiVoice shutting down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title="VerifiVoice API",
        description=(
            "Continuous Safety Monitoring, Policy Violation Detection, and Invariant "
            "Verification Platform for AI Voice Agents."
        ),
        version=settings.app_version,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router)

    static_path = Path(settings.static_dir)
    if static_path.exists() and (static_path / "index.html").exists():
        assets_dir = static_path / "assets"
        if assets_dir.exists():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            """Serve built React SPA for non-API routes."""
            target = static_path / full_path
            if full_path and target.exists() and target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(static_path / "index.html"))

    return application


app = create_app()
