"""
Structured logging configuration using structlog.

Provides JSON-formatted logs with context and tracing for production environments.
"""

import logging
import sys
from typing import Any, Dict

import structlog


def setup_logging(
    log_level: str = "INFO",
    json_logs: bool = True,
    include_timestamp: bool = True,
) -> None:
    """
    Configure structured logging for the application.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_logs: If True, output logs as JSON; otherwise use console format
        include_timestamp: Include ISO timestamps in logs
    """
    # Set log level
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(level=level, stream=sys.stdout, format="%(message)s")

    # Configure structlog processors
    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    # Add timestamp if requested
    if include_timestamp:
        processors.insert(0, structlog.processors.TimeStamper(fmt="iso"))

    # Choose renderer based on output format
    if json_logs:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())

    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.BoundLogger:
    """
    Get a structured logger instance.

    Args:
        name: Logger name (typically __name__)

    Returns:
        Configured structlog logger
    """
    return structlog.get_logger(name)


class LogContext:
    """
    Context manager for adding structured context to logs.

    Example:
        with LogContext(request_id="123", user_id="456"):
            logger.info("processing_request")
    """

    def __init__(self, **context: Any):
        """
        Initialize log context.

        Args:
            **context: Key-value pairs to add to log context
        """
        self.context = context

    def __enter__(self):
        """Bind context to structlog."""
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(**self.context)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Clear context from structlog."""
        structlog.contextvars.clear_contextvars()


def log_function_call(logger: structlog.BoundLogger):
    """
    Decorator to log function entry and exit.

    Args:
        logger: Structlog logger instance

    Example:
        @log_function_call(logger)
        async def process_audio(data: bytes):
            ...
    """

    def decorator(func):
        async def async_wrapper(*args, **kwargs):
            logger.debug(
                "function_called",
                function=func.__name__,
                args=len(args),
                kwargs=list(kwargs.keys()),
            )
            try:
                result = await func(*args, **kwargs)
                logger.debug("function_completed", function=func.__name__)
                return result
            except Exception as e:
                logger.error(
                    "function_failed",
                    function=func.__name__,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise

        def sync_wrapper(*args, **kwargs):
            logger.debug(
                "function_called",
                function=func.__name__,
                args=len(args),
                kwargs=list(kwargs.keys()),
            )
            try:
                result = func(*args, **kwargs)
                logger.debug("function_completed", function=func.__name__)
                return result
            except Exception as e:
                logger.error(
                    "function_failed",
                    function=func.__name__,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise

        # Return appropriate wrapper based on function type
        import asyncio

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


class RequestLogger:
    """
    FastAPI middleware for logging HTTP requests with structured context.
    """

    def __init__(self, app):
        self.app = app
        self.logger = get_logger("api.requests")

    async def __call__(self, scope, receive, send):
        """
        ASGI middleware to log requests.

        Args:
            scope: ASGI scope
            receive: ASGI receive callable
            send: ASGI send callable
        """
        if scope["type"] == "http":
            request_id = scope.get("headers", {}).get("x-request-id", "unknown")

            with LogContext(
                request_id=request_id,
                method=scope["method"],
                path=scope["path"],
            ):
                self.logger.info("request_received")

                try:
                    await self.app(scope, receive, send)
                    self.logger.info("request_completed")
                except Exception as e:
                    self.logger.error(
                        "request_failed",
                        error=str(e),
                        error_type=type(e).__name__,
                    )
                    raise
        else:
            await self.app(scope, receive, send)
