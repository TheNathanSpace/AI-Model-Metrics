"""Built-in Streamable HTTP MCP server exposing the full LLM catalog query surface."""

from __future__ import annotations

import json
from typing import Annotated

from mcp.server.lowlevel.server import StreamableHTTPASGIApp
from mcp.server.mcpserver import MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp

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
    ModelQuery,
    ModelSearchResponse,
    PublicMetaResponse,
    RateLimitSummary,
    compare_models,
    get_filter_facets,
    get_model_detail,
    get_public_meta,
    search_models,
)
from llm_rankings.refresh import database_ready, is_refresh_in_progress, last_refresh_at_iso

_READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

_SERVER_INSTRUCTIONS = (
    "Search, filter, sort, rank, and compare LLM models with up-to-date OpenRouter metadata, "
    "Artificial Analysis intelligence, coding, and progress benchmarks, pricing, throughput, latency, "
    "open-weights status, parameter counts, and per-provider endpoints.\n\n"
    f"- Coding score formula: {CODING_BENCHMARK_FORMULA}\n"
    f"- Usage cost formula: {USAGE_COST_FORMULA}\n"
    "- Call list_filters first when you want valid creator names, modalities, or current numeric/date bounds.\n"
    "- Call search_models to filter and rank models across any combination of dimensions.\n"
    "- Call get_model or compare_models for full model details and all per-provider endpoint stats."
)


def create_mcp_server(*, rate_limit: RateLimitSummary | None = None) -> MCPServer:
    """Create the read-only MCPServer instance backed by the shared query engine."""
    mcp = MCPServer(
        name="ai-model-metrics",
        title="AI Model Metrics",
        description="Filter, rank, and compare LLM models by benchmarks, pricing, speed, specs, and providers.",
        instructions=_SERVER_INSTRUCTIONS,
        version="1.0.0",
    )

    @mcp.tool(
        name="search_models",
        title="Search and Rank LLM Models",
        description=(
            "Filter, sort, rank, and paginate LLM models across all catalog dimensions: "
            "name/slug search, creators, input/output modalities, open weights, "
            "intelligence, coding, and progress benchmarks, "
            "context window, parameter size, input/output price, throughput, latency, release date, "
            "knowledge cutoff, and optional 90/10 blended workload usage cost."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def tool_search_models(
        query: Annotated[
            str | None,
            Field(
                description=(
                    "Name/slug search (case-insensitive; punctuation ignored except decimal points; "
                    "whole numeric spans; comma = OR; leading '-' excludes, e.g. 'claude, gpt 5, -mini')."
                )
            ),
        ] = None,
        ids: Annotated[
            list[str] | None,
            Field(description="Restrict to exact OpenRouter model IDs (e.g. ['openai/gpt-4o'])."),
        ] = None,
        creators: Annotated[
            list[str] | None,
            Field(
                description="Filter by creator display label or raw slug (case-insensitive, OR across values)."
            ),
        ] = None,
        input_modalities: Annotated[
            list[InputModality] | None,
            Field(
                description="Model must support every listed input modality (text, image, file, audio, video)."
            ),
        ] = None,
        output_modalities: Annotated[
            list[OutputModality] | None,
            Field(
                description=(
                    "Model must support every listed output modality "
                    "(text, image, embeddings, audio, video, rerank, speech, transcription)."
                )
            ),
        ] = None,
        open_weights: Annotated[
            bool | None,
            Field(
                description="True for open-weights only, False for closed-weights only, null for any."
            ),
        ] = None,
        intelligence_min: Annotated[
            float | None, Field(description="Minimum intelligence index.")
        ] = None,
        intelligence_max: Annotated[
            float | None, Field(description="Maximum intelligence index.")
        ] = None,
        coding_min: Annotated[
            float | None, Field(description="Minimum blended coding score.")
        ] = None,
        coding_max: Annotated[
            float | None, Field(description="Maximum blended coding score.")
        ] = None,
        progress_min: Annotated[
            float | None, Field(description="Minimum Artificial Analysis Progress Index v1.")
        ] = None,
        progress_max: Annotated[
            float | None, Field(description="Maximum Artificial Analysis Progress Index v1.")
        ] = None,
        context_length_min: Annotated[
            int | None, Field(ge=0, description="Minimum context length in tokens.")
        ] = None,
        context_length_max: Annotated[
            int | None, Field(ge=0, description="Maximum context length in tokens.")
        ] = None,
        parameters_b_min: Annotated[
            float | None, Field(ge=0, description="Minimum parameter size (billions).")
        ] = None,
        parameters_b_max: Annotated[
            float | None, Field(ge=0, description="Maximum parameter size (billions).")
        ] = None,
        pricing_input_min: Annotated[
            float | None, Field(ge=0, description="Minimum listed input $/1M tokens.")
        ] = None,
        pricing_input_max: Annotated[
            float | None, Field(ge=0, description="Maximum listed input $/1M tokens.")
        ] = None,
        pricing_output_min: Annotated[
            float | None, Field(ge=0, description="Minimum listed output $/1M tokens.")
        ] = None,
        pricing_output_max: Annotated[
            float | None, Field(ge=0, description="Maximum listed output $/1M tokens.")
        ] = None,
        throughput_min: Annotated[
            float | None, Field(ge=0, description="Minimum p50 throughput (tokens/sec).")
        ] = None,
        throughput_max: Annotated[
            float | None, Field(ge=0, description="Maximum p50 throughput (tokens/sec).")
        ] = None,
        latency_ms_min: Annotated[
            float | None, Field(ge=0, description="Minimum p50 latency (ms).")
        ] = None,
        latency_ms_max: Annotated[
            float | None, Field(ge=0, description="Maximum p50 latency (ms).")
        ] = None,
        created_after: Annotated[
            str | None,
            Field(description="Minimum creation date (ISO-8601 like '2025-10-01' or epoch ms)."),
        ] = None,
        created_before: Annotated[
            str | None,
            Field(description="Maximum creation date (ISO-8601 like '2026-01-01' or epoch ms)."),
        ] = None,
        knowledge_cutoff_after: Annotated[
            str | None,
            Field(description="Minimum knowledge cutoff date (ISO-8601 or epoch ms)."),
        ] = None,
        knowledge_cutoff_before: Annotated[
            str | None,
            Field(description="Maximum knowledge cutoff date (ISO-8601 or epoch ms)."),
        ] = None,
        tokens_millions: Annotated[
            float | None,
            Field(
                gt=0,
                description="Workload size in millions of tokens to compute 90/10 blended usage_cost (USD).",
            ),
        ] = None,
        usage_cost_min: Annotated[
            float | None,
            Field(ge=0, description="Minimum usage_cost in USD (requires tokens_millions)."),
        ] = None,
        usage_cost_max: Annotated[
            float | None,
            Field(ge=0, description="Maximum usage_cost in USD (requires tokens_millions)."),
        ] = None,
        include_missing: Annotated[
            bool,
            Field(
                description="Keep models missing a value for an active filter when True; drop when False."
            ),
        ] = True,
        sort: Annotated[
            str | None,
            Field(
                description=(
                    f"Comma-separated field:direction list (default '{DEFAULT_SORT}'), or 'none' for unsorted. "
                    "Missing values always sort last."
                )
            ),
        ] = None,
        limit: Annotated[
            int, Field(ge=1, le=100, description="Maximum models to return (1–100, default 20).")
        ] = 20,
        offset: Annotated[int, Field(ge=0, description="Pagination offset.")] = 0,
    ) -> ModelSearchResponse:
        parsed = ModelQuery(
            query=query,
            ids=ids or [],
            creators=creators or [],
            input_modalities=input_modalities or [],
            output_modalities=output_modalities or [],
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
        return search_models(get_catalog_snapshot(), parsed)

    @mcp.tool(
        name="get_model",
        title="Get Model Details and Providers",
        description=(
            "Fetch full metadata, benchmark breakdown, optional workload usage cost, "
            "and all per-provider endpoints (pricing, discount, p50/p75/p90/p99 speed, uptime, quantization) "
            "for a single OpenRouter model ID."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def tool_get_model(
        model_id: Annotated[
            str, Field(description="Exact OpenRouter model ID (e.g. 'openai/gpt-4o').")
        ],
        tokens_millions: Annotated[
            float | None,
            Field(
                gt=0,
                description="Optional workload size in millions of tokens to compute usage_cost (USD).",
            ),
        ] = None,
    ) -> ModelDetailResponse:
        detail = get_model_detail(get_catalog_snapshot(), model_id, tokens_millions=tokens_millions)
        if detail is None:
            raise ValueError(f"Model not found: {model_id}")
        return detail

    @mcp.tool(
        name="compare_models",
        title="Compare LLM Models Side-by-Side",
        description=(
            f"Compare up to {MAX_COMPARE_MODELS} models side-by-side by OpenRouter model ID, "
            "with optional 90/10 blended workload usage cost and optional full per-provider endpoint breakdown."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def tool_compare_models(
        model_ids: Annotated[
            list[str],
            Field(description=f"List of 1–{MAX_COMPARE_MODELS} OpenRouter model IDs to compare."),
        ],
        tokens_millions: Annotated[
            float | None,
            Field(
                gt=0,
                description="Optional workload size in millions of tokens to compute usage_cost (USD).",
            ),
        ] = None,
        include_providers: Annotated[
            bool,
            Field(
                description="Include all persisted per-provider endpoints for each matched model."
            ),
        ] = False,
    ) -> ModelCompareResponse:
        return compare_models(
            get_catalog_snapshot(),
            model_ids,
            tokens_millions=tokens_millions,
            include_providers=include_providers,
        )

    @mcp.tool(
        name="list_filters",
        title="List Available Filter Options and Ranges",
        description=(
            "Return all available creators with model counts, supported input/output modalities, "
            "live min/max ranges across all numeric and date metrics, and valid sort field names."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def tool_list_filters() -> FilterFacetsResponse:
        return get_filter_facets(get_catalog_snapshot())

    @mcp.tool(
        name="get_catalog_status",
        title="Get Catalog Freshness and Status",
        description="Return database readiness, last refresh timestamp, model/provider counts, and metric formulas.",
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def tool_get_catalog_status() -> PublicMetaResponse:
        return get_public_meta(
            get_catalog_snapshot(),
            database_ready=database_ready(),
            refresh_in_progress=is_refresh_in_progress(),
            last_refresh_at=last_refresh_at_iso(),
            rate_limit=rate_limit,
        )

    @mcp.resource(
        "catalog://meta",
        name="catalog_meta",
        title="Catalog Metadata",
        description="Current catalog freshness, counts, and metric definitions.",
        mime_type="application/json",
    )
    def resource_meta() -> str:
        payload = get_public_meta(
            get_catalog_snapshot(),
            database_ready=database_ready(),
            refresh_in_progress=is_refresh_in_progress(),
            last_refresh_at=last_refresh_at_iso(),
            rate_limit=rate_limit,
        )
        return json.dumps(payload.model_dump(mode="json"), indent=2)

    @mcp.resource(
        "catalog://filters",
        name="catalog_filters",
        title="Catalog Filter Options",
        description="Live creators, modalities, observed ranges, and valid sort fields.",
        mime_type="application/json",
    )
    def resource_filters() -> str:
        payload = get_filter_facets(get_catalog_snapshot())
        return json.dumps(payload.model_dump(mode="json"), indent=2)

    return mcp


def build_mcp_http_app(
    *,
    rate_limit: RateLimitSummary | None = None,
) -> tuple[ASGIApp, StreamableHTTPSessionManager]:
    """Build the stateless Streamable HTTP ASGI handler and its session manager."""
    mcp = create_mcp_server(rate_limit=rate_limit)
    # Initialize the Streamable HTTP session manager on the MCP server.
    # DNS rebinding localhost-only restriction is disabled so public hostnames behind proxies work.
    mcp.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    session_manager = mcp.session_manager
    asgi_app: ASGIApp = StreamableHTTPASGIApp(session_manager)
    cors_app: ASGIApp = CORSMiddleware(
        app=asgi_app,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=[
            "Mcp-Session-Id",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Reset",
            "Retry-After",
        ],
    )
    return cors_app, session_manager
