"""
Smart Krishi Access — FastAPI Application Entrypoint.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from admin.routes import router as admin_router
from config import LOG_DIR, STATIC_DIR, settings
from database.seed_data import seed_database
from farmer.routes import router as farmer_router

LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "smart_krishi.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("smart_krishi")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing Smart Krishi Access database...")
    seed_database()
    logger.info("Smart Krishi Access ready.")
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.VERSION,
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(farmer_router)
    app.include_router(admin_router)

    @app.get("/health")
    async def health_check():
        return {"status": "ok", "app": settings.APP_NAME, "version": settings.VERSION}

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s", request.url.path)
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": "Internal server error"}, status_code=500)
        return JSONResponse({"detail": "An unexpected error occurred. Please try again."}, status_code=500)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host=settings.HOST, port=settings.PORT, reload=False)
