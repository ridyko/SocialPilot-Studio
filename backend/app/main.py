"""SocialPilot Studio — FastAPI Main Application Entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import ai, analytics, auth, automation, config_api, media, oauth, posts, queue, settings_api, workspaces
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.scheduler.manager import scheduler_manager
from app.services.bootstrap import bootstrap_initial_data
from app.workers.folder_watcher import folder_watcher
from app.workers.upload_worker import upload_worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("socialpilot.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema & seed initial workspaces (BIRUNATIKA & Bloxdayo Studio)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        bootstrap_initial_data(db)
    finally:
        db.close()

    upload_worker.start()
    scheduler_manager.start()
    folder_watcher.start()
    logger.info("SocialPilot Studio backend is ready.")
    yield
    folder_watcher.stop()
    scheduler_manager.stop()
    upload_worker.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Social Media Management & Automatic Content Publisher (Official APIs Only)",
        lifespan=lifespan,
    )

    allowed_origins = [
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_origin_regex=r"^chrome-extension://.*$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}

    app.include_router(auth.router)
    app.include_router(workspaces.router)
    app.include_router(media.router)
    app.include_router(posts.router)
    app.include_router(queue.router)
    app.include_router(oauth.router)
    app.include_router(ai.router)
    app.include_router(automation.router)
    app.include_router(analytics.router)
    app.include_router(config_api.router)
    app.include_router(settings_api.router)

    return app


app = create_app()
