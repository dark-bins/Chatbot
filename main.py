"""AppyFyStore WhatsApp Chatbot — FastAPI application."""

from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

log = structlog.get_logger(__name__)

UPLOADS_DIR = Path("data/uploads")
DB_DIR = Path("data/db")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create directories
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)

    # Initialize database
    from src.models.database import init_db
    await init_db()
    log.info("database_initialized")

    yield

    log.info("app_shutdown")


def create_app() -> FastAPI:
    from config import get_settings
    settings = get_settings()

    app = FastAPI(
        title="AppyFyStore Chatbot",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
    )

    # Static files for uploaded images
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

    # Routers
    from src.webhooks.router import router as webhook_router
    app.include_router(webhook_router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "store": settings.store_name}

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    from config import get_settings
    settings = get_settings()
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_env == "development",
        log_level=settings.app_log_level.lower(),
    )
