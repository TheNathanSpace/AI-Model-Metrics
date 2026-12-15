"""Versioned, read-only public machine API (`/api/v1/*`, mounted at `/v1` on FastAPI)."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from starlette.types import ASGIApp, Receive, Scope, Send

from llm_rankings.database import get_catalog_snapshot
from llm_rankings.or_models import InputModality, OutputModality
from llm_rankings.query import (
    CODING_BENCHMARK_FORMULA,
    DEFAULT_SORT,
    MAX_COMPARE_MODELS,
    USAGE_COST_FORMULA,
    FilterFacetsResponse,
    ModelCompareResponse,
    ModelDetailResponse,
    ModelProvidersResponse,
    ModelQuery,
    ModelSearchResponse,
    PublicMetaResponse,
    RateLimitSummary,
    compare_models,
    get_filter_facets,
    get_model_detail,
    get_model_providers,
    get_public_meta,
    search_models,
)
from llm_rankings.refresh import database_ready, is_refresh_in_progress, last_refresh_at_iso

logger = logging.getLogger(__name__)

_CLIENT_ERROR_DETAIL = "Internal server error"

_API_DESCRIPTION = (
    "Read-only public API for filtering, sorting, ranking, and comparing LLM models, "
    "benchmarks, pricing, and per-provider speed statistics.\n\n"
    f"- **Coding benchmark**: {CODING_BENCHMARK_FORMULA}\n"
    f"- **Usage cost**: {USAGE_COST_FORMULA}\n"
    "- **Sorting**: Missing values always sort last regardless of direction."
)


def _split_csv_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    out: list[str] = []
    for item in values:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                out.append(cleaned)
    return out


def _validation_error_detail(exc: ValidationError | ValueError) -> str:
    if isinstance(exc, ValidationError):
        messages = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", ()) if part != "__root__")
            msg = err.get("msg", "Invalid value")
            messages.append(f"{loc}: {msg}" if loc else msg)
        return "; ".join(messages) or str(exc)
    return str(exc)


class _StripTrailingSlashMiddleware:
    """Normalize trailing slashes without 307 redirects that would drop the `/api` proxy prefix."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            if len(path) > 1 and path.endswith("/"):
                scope = {
                    **scope,
                    "path": path.rstrip("/") or "/",
                    "raw_trailing_slash": True,
                }
        await self.app(scope, receive, send)


def create_public_api_app(*, rate_limit: RateLimitSummary | None = None) -> FastAPI:
    """Create the scoped `/v1` public API FastAPI sub-application."""
    public_app = FastAPI(
        title="AI Model Metrics Public API",
        version="1.0.0",
        description=_API_DESCRIPTION,
        docs_url=None,
        redoc_url=None,
        openapi_url="/openapi.json",
        redirect_slashes=False,
        root_path_in_servers=False,
        servers=[
            {"url": "/api/v1", "description": "Same-origin proxy (default)"},
            {"url": "/v1", "description": "Direct backend"},
        ],
    )

    public_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["*"],
    )
    public_app.add_middleware(_StripTrailingSlashMiddleware)

    @public_app.get("/docs", include_in_schema=False)
    def swagger_ui(request: Request) -> HTMLResponse:
        # Relative openapi.json works both behind `/api/v1/docs` and directly at `/v1/docs`.
        openapi_url = (
            "../openapi.json" if request.scope.get("raw_trailing_slash") else "openapi.json"
        )
        return get_swagger_ui_html(
            openapi_url=openapi_url,
            title=f"{public_app.title} - Swagger UI",
        )

    @public_app.get("/redoc", include_in_schema=False)
    def redoc_ui(request: Request) -> HTMLResponse:
        openapi_url = (
            "../openapi.json" if request.scope.get("raw_trailing_slash") else "openapi.json"
        )
        return get_redoc_html(
            openapi_url=openapi_url,
            title=f"{public_app.title} - ReDoc",
        )

    @public_app.get(
        "/meta",
        response_model=PublicMetaResponse,
        summary="Catalog metadata and freshness",
        tags=["Catalog"],
    )
    def public_meta() -> PublicMetaResponse:
        try:
            snapshot = get_catalog_snapshot()
            return get_public_meta(
                snapshot,
                database_ready=database_ready(),
                refresh_in_progress=is_refresh_in_progress(),
                last_refresh_at=last_refresh_at_iso(),
                rate_limit=rate_limit,
            )
        except Exception as exc:
            logger.exception("Failed to read public API metadata")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc

    @public_app.get(
        "/filters",
        response_model=FilterFacetsResponse,
        summary="Filter facets, observed bounds, and sort options",
        tags=["Catalog"],
    )
    def public_filters() -> FilterFacetsResponse:
        try:
            return get_filter_facets(get_catalog_snapshot())
        except Exception as exc:
            logger.exception("Failed to compute filter facets")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc

    @public_app.get(
        "/models",
        response_model=ModelSearchResponse,
        summary="Search, filter, sort, and rank models",
        tags=["Models"],
    )
    def public_search_models(
        query: Annotated[
            str | None,
            Query(
                description=(
                    "Name/slug search (case-insensitive; punctuation ignored except decimal points; "
                    "whole numeric spans; comma = OR; leading '-' excludes)."
                )
            ),
        ] = None,
        id: Annotated[
            list[str] | None,
            Query(
                description="Restrict to exact OpenRouter model IDs (repeatable or comma-separated)."
            ),
        ] = None,
        creator: Annotated[
            list[str] | None,
            Query(
                description="Filter by creator display label or raw author slug (repeatable, case-insensitive)."
            ),
        ] = None,
        input_modality: Annotated[
            list[InputModality] | None,
            Query(description="Model must support every listed input modality (repeatable)."),
        ] = None,
        output_modality: Annotated[
            list[OutputModality] | None,
            Query(description="Model must support every listed output modality (repeatable)."),
        ] = None,
        open_weights: Annotated[
            bool | None,
            Query(description="true = open weights only, false = closed weights only, omit = any."),
        ] = None,
        intelligence_min: Annotated[
            float | None, Query(description="Minimum intelligence index.")
        ] = None,
        intelligence_max: Annotated[
            float | None, Query(description="Maximum intelligence index.")
        ] = None,
        coding_min: Annotated[
            float | None, Query(description="Minimum blended coding score.")
        ] = None,
        coding_max: Annotated[
            float | None, Query(description="Maximum blended coding score.")
        ] = None,
        progress_min: Annotated[
            float | None, Query(description="Minimum Artificial Analysis Progress Index v1.")
        ] = None,
        progress_max: Annotated[
            float | None, Query(description="Maximum Artificial Analysis Progress Index v1.")
        ] = None,
        context_length_min: Annotated[
            int | None, Query(ge=0, description="Minimum context length (tokens).")
        ] = None,
        context_length_max: Annotated[
            int | None, Query(ge=0, description="Maximum context length (tokens).")
        ] = None,
        parameters_b_min: Annotated[
            float | None, Query(ge=0, description="Minimum parameter size (billions).")
        ] = None,
        parameters_b_max: Annotated[
            float | None, Query(ge=0, description="Maximum parameter size (billions).")
        ] = None,
        pricing_input_min: Annotated[
            float | None, Query(ge=0, description="Minimum listed input $/1M tokens.")
        ] = None,
        pricing_input_max: Annotated[
            float | None, Query(ge=0, description="Maximum listed input $/1M tokens.")
        ] = None,
        pricing_output_min: Annotated[
            float | None, Query(ge=0, description="Minimum listed output $/1M tokens.")
        ] = None,
        pricing_output_max: Annotated[
            float | None, Query(ge=0, description="Maximum listed output $/1M tokens.")
        ] = None,
        throughput_min: Annotated[
            float | None, Query(ge=0, description="Minimum p50 throughput (tok/s).")
        ] = None,
        throughput_max: Annotated[
            float | None, Query(ge=0, description="Maximum p50 throughput (tok/s).")
        ] = None,
        latency_ms_min: Annotated[
            float | None, Query(ge=0, description="Minimum p50 latency (ms).")
        ] = None,
        latency_ms_max: Annotated[
            float | None, Query(ge=0, description="Maximum p50 latency (ms).")
        ] = None,
        created_after: Annotated[
            str | None,
            Query(description="Minimum creation date (ISO-8601 date/datetime or epoch ms)."),
        ] = None,
        created_before: Annotated[
            str | None,
            Query(description="Maximum creation date (ISO-8601 date/datetime or epoch ms)."),
        ] = None,
        knowledge_cutoff_after: Annotated[
            str | None,
            Query(
                description="Minimum knowledge cutoff date (ISO-8601 date/datetime or epoch ms)."
            ),
        ] = None,
        knowledge_cutoff_before: Annotated[
            str | None,
            Query(
                description="Maximum knowledge cutoff date (ISO-8601 date/datetime or epoch ms)."
            ),
        ] = None,
        tokens_millions: Annotated[
            float | None,
            Query(
                gt=0,
                description="Workload size in millions of tokens to compute 90/10 blended usage_cost (USD).",
            ),
        ] = None,
        usage_cost_min: Annotated[
            float | None,
            Query(ge=0, description="Minimum usage_cost in USD (requires tokens_millions)."),
        ] = None,
        usage_cost_max: Annotated[
            float | None,
            Query(ge=0, description="Maximum usage_cost in USD (requires tokens_millions)."),
        ] = None,
        include_missing: Annotated[
            bool,
            Query(
                description="Keep models missing a value for an active filter when true; drop when false."
            ),
        ] = True,
        sort: Annotated[
            str | None,
            Query(
                description=(
                    f"Comma-separated field:direction list (default '{DEFAULT_SORT}'), or 'none' for unsorted. "
                    "Missing values always sort last."
                )
            ),
        ] = None,
        limit: Annotated[int, Query(ge=1, le=500, description="Page size (1–500).")] = 50,
        offset: Annotated[int, Query(ge=0, description="Number of matching models to skip.")] = 0,
    ) -> ModelSearchResponse:
        try:
            parsed = ModelQuery(
                query=query,
                ids=_split_csv_list(id),
                creators=creator or [],
                input_modalities=input_modality or [],
                output_modalities=output_modality or [],
                open_weights=open_weights,
                intelligence_min=intelligence_min,
                intelligence_max=intelligence_max,
                coding_min=coding_min,
                coding_max=coding_max,
                progress_min=progress_min,
                progress_max=progress_max,
                context_length_min=context_length_min,
                context_length_max=context_length_max,
                parameters_b_min=parameters_b_min,
                parameters_b_max=parameters_b_max,
                pricing_input_min=pricing_input_min,
                pricing_input_max=pricing_input_max,
                pricing_output_min=pricing_output_min,
                pricing_output_max=pricing_output_max,
                throughput_min=throughput_min,
                throughput_max=throughput_max,
                latency_ms_min=latency_ms_min,
                latency_ms_max=latency_ms_max,
                created_after=created_after,
                created_before=created_before,
                knowledge_cutoff_after=knowledge_cutoff_after,
                knowledge_cutoff_before=knowledge_cutoff_before,
                tokens_millions=tokens_millions,
                usage_cost_min=usage_cost_min,
                usage_cost_max=usage_cost_max,
                include_missing=include_missing,
                sort=sort,
                limit=limit,
                offset=offset,
            )
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=_validation_error_detail(exc)) from exc

        try:
            return search_models(get_catalog_snapshot(), parsed)
        except Exception as exc:
            logger.exception("Failed to search models")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc

    @public_app.get(
        "/models/compare",
        response_model=ModelCompareResponse,
        summary="Compare models side-by-side",
        tags=["Models"],
    )
    def public_compare_models(
        id: Annotated[
            list[str],
            Query(
                description=(
                    f"OpenRouter model IDs to compare (repeatable or comma-separated, max {MAX_COMPARE_MODELS})."
                )
            ),
        ],
        tokens_millions: Annotated[
            float | None,
            Query(
                gt=0,
                description="Workload size in millions of tokens to compute 90/10 blended usage_cost (USD).",
            ),
        ] = None,
        include_providers: Annotated[
            bool,
            Query(description="Include all per-provider endpoint rows for each matched model."),
        ] = False,
    ) -> ModelCompareResponse:
        try:
            model_ids = _split_csv_list(id)
            return compare_models(
                get_catalog_snapshot(),
                model_ids,
                tokens_millions=tokens_millions,
                include_providers=include_providers,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Failed to compare models")
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc

    @public_app.get(
        "/models/{model_id:path}/providers",
        response_model=ModelProvidersResponse,
        summary="List all provider endpoints for a model",
        tags=["Models"],
    )
    def public_model_providers(model_id: str) -> ModelProvidersResponse:
        try:
            result = get_model_providers(get_catalog_snapshot(), model_id)
        except Exception as exc:
            logger.exception("Failed to read provider endpoints for model %s", model_id)
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc
        if result is None:
            raise HTTPException(status_code=404, detail=f"Model not found: {model_id}")
        return result

    @public_app.get(
        "/models/{model_id:path}",
        response_model=ModelDetailResponse,
        summary="Get full details and provider endpoints for a single model",
        tags=["Models"],
    )
    def public_model_detail(
        model_id: str,
        tokens_millions: Annotated[
            float | None,
            Query(
                gt=0,
                description="Workload size in millions of tokens to compute 90/10 blended usage_cost (USD).",
            ),
        ] = None,
    ) -> ModelDetailResponse:
        try:
            result = get_model_detail(
                get_catalog_snapshot(), model_id, tokens_millions=tokens_millions
            )
        except Exception as exc:
            logger.exception("Failed to read model detail for %s", model_id)
            raise HTTPException(status_code=500, detail=_CLIENT_ERROR_DETAIL) from exc
        if result is None:
            raise HTTPException(status_code=404, detail=f"Model not found: {model_id}")
        return result

    return public_app
