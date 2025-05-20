"""
Main FastAPI application for TranslateLive.

Real-time voice translation conference bridge system.
"""

import signal
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import health, websocket
from app.config import settings
from app.core.context_manager import ContextManager
from app.core.metrics import initialize_metrics
from app.core.pipeline import TranslationPipeline
from app.core.websocket_manager import ConnectionManager
from app.db.redis_client import redis_client
from app.db.repositories.cache import TranslationCache
from app.db.repositories.context import ContextRepository
from app.db.repositories.session import SessionRepository
from app.utils.logging import get_logger, setup_logging


# Setup logging first
setup_logging(
    log_level=settings.log_level,
    json_logs=settings.json_logs,
)

logger = get_logger(__name__)

# Global instances
connection_manager: ConnectionManager = None
session_repo: SessionRepository = None
context_repo: ContextRepository = None
context_manager: ContextManager = None
translation_cache: TranslationCache = None
pipeline: TranslationPipeline = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Handles startup and shutdown events.
    """
    # Startup
    logger.info(
        "application_starting",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )

    # Initialize metrics
    initialize_metrics(settings.app_name, settings.app_version, settings.environment)

    # Initialize connection manager
    global connection_manager, session_repo, context_repo, context_manager, translation_cache, pipeline
    connection_manager = ConnectionManager()

    # Initialize Redis
    try:
        await redis_client.connect()
        logger.info("redis_initialized")

        # Set Redis in health checker
        health.health_checker.set_redis(redis_client)

        # Initialize repositories
        session_repo = SessionRepository(redis_client)
        context_repo = ContextRepository(redis_client)
        translation_cache = TranslationCache(redis_client)

        # Initialize context manager
        context_manager = ContextManager(context_repo)

        # Initialize translation pipeline
        pipeline = TranslationPipeline(
            context_manager=context_manager,
            translation_cache=translation_cache,
        )
        await pipeline.initialize()

        logger.info("all_services_initialized")

    except Exception as e:
        logger.error("initialization_failed", error=str(e))
        # Continue without Redis (degraded mode)
        logger.warning("running_in_degraded_mode")

    # Set connection manager in health checker
    health.health_checker.set_connection_manager(connection_manager)

    # Set connection manager in websocket router
    websocket.set_connection_manager(connection_manager)

    # Set global instances in websocket module
    websocket.set_global_instances(
        session_repo=session_repo,
        pipeline=pipeline,
    )

    logger.info("application_started")

    yield

    # Shutdown
    logger.info("application_shutting_down")

    # Shutdown pipeline
    if pipeline:
        await pipeline.shutdown()

    # Close all WebSocket connections
    if connection_manager:
        await connection_manager.shutdown()

    # Close Redis connections
    await redis_client.close()

    logger.info("application_shutdown_complete")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Real-time voice translation conference bridge system",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# Add CORS middleware
if settings.cors_enabled:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Include routers
app.include_router(health.router)
app.include_router(websocket.router)


@app.get("/", include_in_schema=False)
async def root():
    """Root endpoint."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs" if settings.debug else "disabled",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler."""
    logger.error(
        "unhandled_exception",
        error=str(exc),
        error_type=type(exc).__name__,
        path=request.url.path,
    )

    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": str(exc) if settings.debug else "An error occurred",
        },
    )


def handle_shutdown_signal(signum, frame):
    """Handle shutdown signals gracefully."""
    logger.info("shutdown_signal_received", signal=signum)
    sys.exit(0)


# Register signal handlers
signal.signal(signal.SIGINT, handle_shutdown_signal)
signal.signal(signal.SIGTERM, handle_shutdown_signal)


if __name__ == "__main__":
    import uvicorn

    logger.info(
        "starting_uvicorn",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
    )

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
        access_log=True,
    )
