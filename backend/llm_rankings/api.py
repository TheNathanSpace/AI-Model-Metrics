import asyncio
import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from llm_rankings.coding_benchmarks import read_coding_benchmark_error
from llm_rankings.combined_models import CombinedModel
from llm_rankings.database import get_all_models
from llm_rankings.export import (
    ExportResponse,
    build_export_response,
    configured_export_base_url,
)
from llm_rankings.mcp_server import build_mcp_http_app
from llm_rankings.or_unknown import read_openrouter_unknown_attributes
from llm_rankings.progress_index import read_progress_benchmark_error
from llm_rankings.public_api import create_public_api_app
from llm_rankings.query import RateLimitSummary
from llm_rankings.rate_limit import (
    DEFAULT_MCP_BURST,
    DEFAULT_MCP_RPM,
    DEFAULT_PUBLIC_API_BURST,
    DEFAULT_PUBLIC_API_RPM,
    RateLimitMiddleware,
    TokenBucketRateLimiter,
    read_rate_limit_per_minute,
)
from llm_rankings.refresh import (
    database_ready,
    is_refresh_in_progress,
    last_refresh_at_iso,
    refresh_if_stale,
    startup_data_load,
)
from llm_rankings.util import (
    bootstrap_env_from_argv,
    get_env_var,
    is_truthy_env,
    setup_logging,
    validate_env_vars,
)
from llm_rankings.web_enrichment import (
    enrichment_in_progress,
    last_enrichment_completed_at_iso,
    read_lifetime_cost_usd,
    start_enrichment_worker,
    stop_enrichment_worker,
)

bootstrap_env_from_argv()
setup_logging()
logger = logging.getLogger(__name__)


class _DropHealthAccessLog(logging.Filter):
    """Uvicorn's access log would otherwise record every Compose health check."""

    def filter(self, record: logging.LogRecord) -> bool:
        return " /health " not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_DropHealthAccessLog())

validate_env_vars()
frontend_port = get_env_var("FRONTEND_PORT")
backend_port = get_env_var("BACKEND_PORT")

# How often the in-process checker wakes to call refresh_if_stale (hard 24h gate).
_REFRESH_CHECK_INTERVAL_SECONDS = 60 * 60

_CLIENT_ERROR_DETAIL = "Internal server error"

# One export at a time, then a quiet period, so a public GET /export cannot be hammered.
_EXPORT_INTERVAL_SECONDS = 60
_export_state_lock = threading.Lock()
_export_in_flight = False
_export_completed_at = 0.0


def _log_background_refresh(task: asyncio.Task[object], *, label: str) -> None:
    try:
        task.result()
    except asyncio.CancelledError:
        logger.info("%s cancelled", label)
    except Exception:
        logger.exception("%s failed", label)


async def _periodic_refresh_loop() -> None:
    while True:
        await asyncio.sleep(_REFRESH_CHECK_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(refresh_if_stale, reason="scheduler")
        except Exception:
            logger.exception("Scheduled refresh check failed")


class _RequestLogMiddleware:
    """Pure ASGI request logger (safe for streaming/SSE responses such as MCP)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        if path == "/health":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        started = time.perf_counter()
        status_code: int | None = None

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            logger.exception(
                "%s %s failed after %.0fms",
                method,
                path,
                (time.perf_counter() - started) * 1000,
            )
            raise

        logger.info(
            "%s %s %s %.0fms",
            method,
            path,
            status_code if status_code is not None else "-",
            (time.perf_counter() - started) * 1000,
        )


def _begin_export() -> None:
    global _export_in_flight
    with _export_state_lock:
        now = time.monotonic()
        if _export_in_flight:
            logger.warning("Rejected GET /export: another export is in progress")
            raise HTTPException(status_code=429, detail="Export already in progress")
        if _export_completed_at > 0 and now - _export_completed_at < _EXPORT_INTERVAL_SECONDS:
            logger.warning("Rejected GET /export: cooldown")
            raise HTTPException(
                status_code=429,
                detail="Export is limited to one completed response per minute",
            )
        _export_in_flight = True


def _finish_export(*, completed: bool) -> None:
    global _export_in_flight, _export_completed_at
    with _export_state_lock:
        _export_in_flight = False
        if completed:
            _export_completed_at = time.monotonic()


class AppMeta(BaseModel):
    enrichment_cost_usd: float = Field(
        description="Lifetime USD spent on opt-in OpenRouter batch web enrichment"
    )
    last_refresh_at: str | None = Field(
        description="ISO-8601 UTC timestamp of the last successful model data refresh"
    )
    last_enrichment_completed_at: str | None = Field(
        description=(
            "ISO-8601 UTC timestamp of the last web enrichment run that reached "
            "a terminal status. A new batch waits 24h after this time."
        )
    )
    enrichment_in_progress: bool = Field(
        description="True while a saved OpenRouter enrichment batch has not finished"
    )
    database_ready: bool = Field(description="True when the live model SQLite file exists")
    refresh_in_progress: bool = Field(
        description="True while a background or CLI refresh is rebuilding the database"
    )
    export_base_url: str | None = Field(
        description=(
            "EXPORT_BASE_URL when set. Startup replaces local data from that "
            "instance, and the page warns until the process restarts without it."
        )
    )
    openrouter_unknown_attributes: list[str] = Field(
        description=(
            "OpenRouter response attributes ignored on the last live models or "
            "endpoints fetch. Empty when those fetches matched this build."
        )
    )
    coding_benchmark_error: str | None = Field(
        description=(
            "Short error from the last coding-benchmark fetch that failed. "
            "Null after a successful fetch. A skipped fetch leaves this as it is."
        )
    )
    progress_benchmark_error: str | None = Field(
        description=(
            "Short error from the last Progress Index fetch that failed. "
            "Null after a successful fetch."
        )
    )


def create_app(
    *,
    enable_api_docs: bool | None = None,
    enable_public_api: bool | None = None,
    enable_mcp: bool | None = None,
    public_api_rpm: int | None = None,
    mcp_rpm: int | None = None,
    run_background_tasks: bool = True,
) -> FastAPI:
    """Create the FastAPI application with opt-in public API (`/v1`) and MCP (`/mcp`)."""
    api_docs_enabled = (
        is_truthy_env("ENABLE_API_DOCS") if enable_api_docs is None else enable_api_docs
    )
    public_api_enabled = (
        is_truthy_env("ENABLE_PUBLIC_API") if enable_public_api is None else enable_public_api
    )
    mcp_enabled = is_truthy_env("ENABLE_MCP") if enable_mcp is None else enable_mcp

    mcp_session_manager = None
    rate_limited_mcp: ASGIApp | None = None
    if mcp_enabled:
        resolved_mcp_rpm = (
            read_rate_limit_per_minute("MCP_RATE_LIMIT_PER_MINUTE", DEFAULT_MCP_RPM)
            if mcp_rpm is None
            else mcp_rpm
        )
        mcp_limiter = TokenBucketRateLimiter(
            requests_per_minute=resolved_mcp_rpm,
            burst=DEFAULT_MCP_BURST,
        )
        mcp_asgi, mcp_session_manager = build_mcp_http_app(
            rate_limit=RateLimitSummary(
                requests_per_minute=mcp_limiter.requests_per_minute,
                burst=mcp_limiter.burst,
            )
        )
        rate_limited_mcp = RateLimitMiddleware(
            mcp_asgi,
            limiter=mcp_limiter,
            scope_label="mcp",
            cors_allow_origin="*",
        )
        logger.info(
            "MCP server enabled at /mcp (rate limit: %d req/min, burst %d)",
            mcp_limiter.requests_per_minute,
            mcp_limiter.burst,
        )
    else:
        logger.info("MCP server disabled (set ENABLE_MCP=true to enable)")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            if mcp_session_manager is not None:
                await stack.enter_async_context(mcp_session_manager.run())

            startup_load: asyncio.Task[object] | None = None
            checker: asyncio.Task[object] | None = None
            if run_background_tasks:
                # Never block serving on import/refresh. Enrichment runs on its own thread
                # and patches the live DB when the batch finishes.
                start_enrichment_worker()
                startup_load = asyncio.create_task(
                    asyncio.to_thread(startup_data_load),
                    name="startup-data-load",
                )
                startup_load.add_done_callback(
                    lambda task: _log_background_refresh(task, label="Startup data load")
                )
                checker = asyncio.create_task(_periodic_refresh_loop(), name="refresh-checker")
            try:
                yield
            finally:
                if run_background_tasks:
                    # Cancel without waiting on to_thread refresh work. The enrichment thread
                    # is a daemon; process exit releases its lock. active_batch.json remains.
                    stop_enrichment_worker()
                    tasks = {task for task in (startup_load, checker) if task is not None}
                    for task in tasks:
                        task.cancel()
                    if tasks:
                        await asyncio.wait(tasks, timeout=5.0)

    fastapi_app = FastAPI(
        title="AI Model Metrics!!",
        lifespan=lifespan,
        docs_url="/docs" if api_docs_enabled else None,
        redoc_url="/redoc" if api_docs_enabled else None,
        openapi_url="/openapi.json" if api_docs_enabled else None,
    )

    origins = [
        f"http://localhost:{frontend_port}",
        f"http://localhost:{backend_port}",
    ]

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    fastapi_app.add_middleware(_RequestLogMiddleware)

    @fastapi_app.get("/health")
    def health_check():
        return {"status": "ok"}

    @fastapi_app.get("/meta", response_model=AppMeta)
    def get_meta():
        try:
            return AppMeta(
                enrichment_cost_usd=read_lifetime_cost_usd(),
                last_refresh_at=last_refresh_at_iso(),
                last_enrichment_completed_at=last_enrichment_completed_at_iso(),
                enrichment_in_progress=enrichment_in_progress(),
                database_ready=database_ready(),
                refresh_in_progress=is_refresh_in_progress(),
                export_base_url=configured_export_base_url(),
                openrouter_unknown_attributes=read_openrouter_unknown_attributes(),
                coding_benchmark_error=read_coding_benchmark_error(),
                progress_benchmark_error=read_progress_benchmark_error(),
            )
        except Exception as e:
            logger.exception("Failed to read app metadata")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from e

    @fastapi_app.get("/models", response_model=list[CombinedModel])
    def get_models():
        try:
            return get_all_models()
        except Exception as e:
            logger.exception("Failed to retrieve models")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from e

    @fastapi_app.get("/export", response_model=ExportResponse)
    def export():
        """Return models, provider endpoints, and durable caches for a full local restore."""
        _begin_export()
        completed = False
        try:
            payload = build_export_response()
            completed = True
            return payload
        except Exception as e:
            logger.exception("Failed to export instance data")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from e
        finally:
            _finish_export(completed=completed)

    if public_api_enabled:
        resolved_api_rpm = (
            read_rate_limit_per_minute("PUBLIC_API_RATE_LIMIT_PER_MINUTE", DEFAULT_PUBLIC_API_RPM)
            if public_api_rpm is None
            else public_api_rpm
        )
        api_limiter = TokenBucketRateLimiter(
            requests_per_minute=resolved_api_rpm,
            burst=DEFAULT_PUBLIC_API_BURST,
        )
        public_sub_app = create_public_api_app(
            rate_limit=RateLimitSummary(
                requests_per_minute=api_limiter.requests_per_minute,
                burst=api_limiter.burst,
            )
        )
        rate_limited_public_app = RateLimitMiddleware(
            public_sub_app,
            limiter=api_limiter,
            scope_label="public_api",
            cors_allow_origin="*",
        )
        fastapi_app.mount("/v1", rate_limited_public_app)
        logger.info(
            "Public API enabled at /v1 (rate limit: %d req/min, burst %d)",
            api_limiter.requests_per_minute,
            api_limiter.burst,
        )
    else:
        logger.info("Public API disabled (set ENABLE_PUBLIC_API=true to enable)")

    if rate_limited_mcp is not None:
        # Direct Routes avoid FastAPI/Starlette Mount 307 redirects on POST /mcp.
        fastapi_app.router.routes.append(
            Route("/mcp", endpoint=rate_limited_mcp, include_in_schema=False)
        )
        fastapi_app.router.routes.append(
            Route("/mcp/", endpoint=rate_limited_mcp, include_in_schema=False)
        )

    return fastapi_app


app = create_app()


if __name__ == "__main__":
    validate_env_vars()
    host = get_env_var("BACKEND_HOST")
    port = int(get_env_var("BACKEND_PORT"))
    uvicorn.run(app, host=host, port=port)
