"""
Health check endpoints for monitoring and orchestration.

Provides liveness, readiness, and detailed health status endpoints.
"""

import asyncio
from datetime import datetime
from typing import Dict, Optional

from fastapi import APIRouter, Response, status

from app.config import settings
from app.utils.logging import get_logger


logger = get_logger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


# Track application start time
start_time = datetime.utcnow()


class HealthChecker:
    """
    Health checker for various application dependencies.
    """

    def __init__(self):
        self.redis_client = None
        self.connection_manager = None

    def set_redis(self, redis_client):
        """Set Redis client for health checks."""
        self.redis_client = redis_client

    def set_connection_manager(self, manager):
        """Set connection manager for health checks."""
        self.connection_manager = manager

    async def check_redis(self) -> Dict[str, any]:
        """
        Check Redis connectivity.

        Returns:
            Status dict with healthy boolean and optional error
        """
        if not self.redis_client:
            return {"healthy": False, "error": "Redis client not initialized"}

        try:
            # Simple ping to check connectivity
            await asyncio.wait_for(
                self.redis_client.ping(),
                timeout=2.0
            )
            return {"healthy": True}
        except asyncio.TimeoutError:
            return {"healthy": False, "error": "Redis ping timeout"}
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    def check_connection_manager(self) -> Dict[str, any]:
        """
        Check connection manager status.

        Returns:
            Status dict with healthy boolean and stats
        """
        if not self.connection_manager:
            return {"healthy": False, "error": "Connection manager not initialized"}

        try:
            stats = self.connection_manager.get_stats()
            return {
                "healthy": True,
                "active_connections": stats["active_connections"],
                "active_meetings": stats["active_meetings"],
            }
        except Exception as e:
            return {"healthy": False, "error": str(e)}


# Global health checker instance
health_checker = HealthChecker()


@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness():
    """
    Liveness probe endpoint.

    Returns 200 if the application is running.
    Used by Kubernetes to determine if pod should be restarted.
    """
    return {"status": "alive"}


@router.get("/ready", status_code=status.HTTP_200_OK)
async def readiness(response: Response):
    """
    Readiness probe endpoint.

    Returns 200 if the application is ready to serve traffic.
    Used by Kubernetes to determine if pod should receive traffic.
    """
    # Check Redis connectivity
    redis_status = await health_checker.check_redis()

    if not redis_status["healthy"]:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "reason": "Redis unavailable",
            "details": redis_status,
        }

    return {"status": "ready"}


@router.get("/", status_code=status.HTTP_200_OK)
async def health_status(response: Response):
    """
    Detailed health status endpoint.

    Returns comprehensive health information about all dependencies.
    """
    # Calculate uptime
    uptime_seconds = (datetime.utcnow() - start_time).total_seconds()

    # Check all dependencies
    redis_status = await health_checker.check_redis()
    cm_status = health_checker.check_connection_manager()

    # Determine overall health
    all_healthy = redis_status["healthy"] and cm_status["healthy"]

    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "healthy" if all_healthy else "unhealthy",
        "timestamp": datetime.utcnow().isoformat(),
        "uptime_seconds": uptime_seconds,
        "version": settings.app_version,
        "environment": settings.environment,
        "dependencies": {
            "redis": redis_status,
            "connection_manager": cm_status,
        },
    }


@router.get("/metrics", status_code=status.HTTP_200_OK)
async def metrics_summary():
    """
    Basic metrics summary (not Prometheus format).

    Returns application metrics in JSON format.
    """
    uptime_seconds = (datetime.utcnow() - start_time).total_seconds()

    cm_stats = {}
    if health_checker.connection_manager:
        cm_stats = health_checker.connection_manager.get_stats()

    return {
        "uptime_seconds": uptime_seconds,
        "connections": cm_stats,
        "config": {
            "environment": settings.environment,
            "log_level": settings.log_level,
            "workers": settings.workers,
        },
    }
