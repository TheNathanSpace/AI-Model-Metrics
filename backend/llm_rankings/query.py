"""Shared catalog query, filtering, sorting, comparison, and facet logic.

Used by both the public REST API (`/api/v1/*`) and the built-in MCP server (`/mcp`).
"""

from __future__ import annotations

import datetime
import math
import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_rankings.combined_models import CombinedModel
from llm_rankings.database import CatalogSnapshot
from llm_rankings.or_models import InputModality, OutputModality
from llm_rankings.provider_choice import INPUT_WEIGHT, OUTPUT_WEIGHT, choose_provider
from llm_rankings.provider_endpoints import ModelProviderEndpoint

SortDirection = Literal["asc", "desc"]

_NUMBER_SPAN_RE = re.compile(r"\d+(?:\.\d+)*")
_NUMBER_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)*$")
_NUMERIC_TIMESTAMP_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SLUG_SPLIT_RE = re.compile(r"[-_]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]")

INPUT_MODALITY_ORDER: tuple[InputModality, ...] = (
    InputModality.TEXT,
    InputModality.IMAGE,
    InputModality.FILE,
    InputModality.AUDIO,
    InputModality.VIDEO,
)

OUTPUT_MODALITY_ORDER: tuple[OutputModality, ...] = (
    OutputModality.TEXT,
    OutputModality.IMAGE,
    OutputModality.EMBEDDINGS,
    OutputModality.AUDIO,
    OutputModality.VIDEO,
    OutputModality.RERANK,
    OutputModality.SPEECH,
    OutputModality.TRANSCRIPTION,
)

CANONICAL_SORT_FIELDS: tuple[str, ...] = (
    "intelligence",
    "coding",
    "progress",
    "name",
    "creator",
    "open_weights",
    "size",
    "context_length",
    "usage_cost",
    "pricing_input",
    "pricing_output",
    "throughput",
    "latency_ms",
    "created",
    "knowledge_cutoff",
)

_SORT_FIELD_ALIASES: dict[str, str] = {
    "intelligence": "intelligence",
    "benchmark_or_intelligence_index": "intelligence",
    "coding": "coding",
    "benchmark_coding": "coding",
    "progress": "progress",
    "benchmark_progress": "progress",
    "name": "name",
    "creator": "creator",
    "open_weights": "open_weights",
    "openWeights": "open_weights",
    "is_open_weights": "open_weights",
    "size": "size",
    "parameters_b": "size",
    "context_length": "context_length",
    "context": "context_length",
    "usage_cost": "usage_cost",
    "cost": "usage_cost",
    "pricing_input": "pricing_input",
    "inputCost": "pricing_input",
    "pricing_output": "pricing_output",
    "outputCost": "pricing_output",
    "throughput": "throughput",
    "latency_ms": "latency_ms",
    "latency": "latency_ms",
    "created": "created",
    "knowledge_cutoff": "knowledge_cutoff",
    "cutoff": "knowledge_cutoff",
}

DEFAULT_SORT = "intelligence:desc"
MAX_COMPARE_MODELS = 20

CODING_BENCHMARK_FORMULA = (
    "0.60 * FrontierCode 2.0 + 0.40 * Terminal-Bench 4.1 (rounded to 1 decimal)"
)
USAGE_COST_FORMULA = "tokens_millions * (0.90 * pricing_input + 0.10 * pricing_output) in USD"


def creator_label(slug: str | None, model_name: str | None) -> str:
    """Display form of an OpenRouter author slug, matching the web UI."""
    if not slug:
        return ""
    if model_name:
        separator = model_name.find(": ")
        if separator > 0:
            return model_name[:separator]
        parts = model_name.split(None, 1)
        if parts:
            leading_word = parts[0]
            token = _NON_ALNUM_RE.sub("", leading_word.lower())
            compact = _NON_ALNUM_RE.sub("", slug.lower())
            if token and compact.startswith(token):
                return leading_word
    return " ".join(part[0].upper() + part[1:] for part in _SLUG_SPLIT_RE.split(slug) if part)


def normalize_search_text(text: str) -> str:
    """Lowercase text, keeping decimal points between digits and turning other punctuation into spaces."""
    lower = text.lower()
    chars: list[str] = []
    length = len(lower)
    for index, ch in enumerate(lower):
        if ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch.isspace():
            chars.append(ch)
            continue
        prev_ch = lower[index - 1] if index > 0 else ""
        next_ch = lower[index + 1] if index + 1 < length else ""
        if ch == "." and ("0" <= prev_ch <= "9") and ("0" <= next_ch <= "9"):
            chars.append(".")
            continue
        chars.append(" ")
    return "".join(chars)


def _query_words(text: str) -> list[str]:
    return [word for word in normalize_search_text(text).split() if word]


def _field_matches_words(field: str | None, words: list[str]) -> bool:
    if not field or not words:
        return False
    normalized = normalize_search_text(field)
    spans = set(_NUMBER_SPAN_RE.findall(normalized))
    for word in words:
        if _NUMBER_TOKEN_RE.match(word):
            if word not in spans:
                return False
        elif word not in normalized:
            return False
    return True


def _model_matches_words(name: str | None, slug: str | None, words: list[str]) -> bool:
    return _field_matches_words(name, words) or _field_matches_words(slug, words)


def passes_name_query(
    name: str | None,
    slug: str | None,
    query: str | None,
    include_missing: bool,
) -> bool:
    """Match model name/slug using UI search semantics (comma OR, leading `-` exclude, whole numeric spans)."""
    if not query:
        return True
    trimmed = query.strip()
    if not trimmed:
        return True

    units = [unit.strip() for unit in trimmed.split(",") if unit.strip()]
    includes: list[list[str]] = []
    excludes: list[list[str]] = []

    for unit in units:
        if unit.startswith("-"):
            words = _query_words(unit[1:])
            if words:
                excludes.append(words)
            continue
        words = _query_words(unit)
        if words:
            includes.append(words)

    if not includes and not excludes:
        return True

    if not name and not slug:
        return include_missing

    if includes and not any(_model_matches_words(name, slug, words) for words in includes):
        return False

    for words in excludes:
        if _model_matches_words(name, slug, words):
            return False

    return True


def compute_usage_cost(
    tokens_millions: float | None,
    pricing_input: float | None,
    pricing_output: float | None,
) -> float | None:
    """Dollar cost of ``tokens_millions`` million tokens at listed 90/10 input/output blend."""
    if tokens_millions is None or pricing_input is None or pricing_output is None:
        return None
    return tokens_millions * (INPUT_WEIGHT * pricing_input + OUTPUT_WEIGHT * pricing_output)


def parse_timestamp_ms(
    value: str | int | float | None,
    *,
    end_of_day_for_date_only: bool = False,
) -> float | None:
    """Parse an ISO-8601 date/datetime string or epoch-millisecond number into epoch milliseconds."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Timestamp cannot be a boolean")
    if isinstance(value, int | float):
        if not math.isfinite(value):
            raise ValueError("Timestamp must be finite")
        return float(value)

    text = value.strip()
    if not text:
        return None
    if _NUMERIC_TIMESTAMP_RE.match(text):
        parsed_num = float(text)
        if not math.isfinite(parsed_num):
            raise ValueError("Timestamp must be finite")
        return parsed_num
    if _DATE_ONLY_RE.match(text):
        day = datetime.date.fromisoformat(text)
        if end_of_day_for_date_only:
            dt = datetime.datetime(
                day.year, day.month, day.day, 23, 59, 59, 999000, tzinfo=datetime.UTC
            )
        else:
            dt = datetime.datetime(day.year, day.month, day.day, 0, 0, 0, tzinfo=datetime.UTC)
        return dt.timestamp() * 1000.0
    normalized = f"{text[:-1]}+00:00" if text.endswith(("Z", "z")) else text
    try:
        dt = datetime.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(
            f"Invalid timestamp '{value}'. Use ISO-8601 (e.g. '2025-10-01' or '2025-10-01T00:00:00Z') "
            "or epoch milliseconds."
        ) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.UTC)
    return dt.timestamp() * 1000.0


class SortSpec(BaseModel):
    """Single sort clause."""

    model_config = ConfigDict(frozen=True)

    field: str = Field(description="Canonical sort field name")
    direction: SortDirection = Field(description="Sort direction: 'asc' or 'desc'")


def parse_sort_spec(sort: str | None) -> list[SortSpec]:
    """Parse ``sort`` query string (e.g. ``intelligence:desc,pricing_input:asc`` or ``none``)."""
    if sort is None:
        return [SortSpec(field="intelligence", direction="desc")]
    trimmed = sort.strip()
    if not trimmed:
        return [SortSpec(field="intelligence", direction="desc")]
    if trimmed.lower() == "none":
        return []

    specs: list[SortSpec] = []
    for raw_part in trimmed.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if ":" in part:
            raw_field, raw_dir = part.rsplit(":", 1)
            raw_field = raw_field.strip()
            direction = raw_dir.strip().lower()
        else:
            raw_field = part
            direction = "desc"
        if direction not in ("asc", "desc"):
            raise ValueError(
                f"Invalid sort direction '{direction}' in '{part}'. Expected 'asc' or 'desc'."
            )
        canonical = _SORT_FIELD_ALIASES.get(raw_field)
        if canonical is None:
            valid = ", ".join(CANONICAL_SORT_FIELDS)
            raise ValueError(f"Unknown sort field '{raw_field}'. Valid fields: {valid}")
        specs.append(SortSpec(field=canonical, direction=direction))  # type: ignore[arg-type]

    if not specs:
        return [SortSpec(field="intelligence", direction="desc")]
    return specs


def format_sort_specs(specs: list[SortSpec]) -> str:
    """Serialize parsed sort specs to canonical string representation."""
    if not specs:
        return "none"
    return ",".join(f"{spec.field}:{spec.direction}" for spec in specs)


def _check_bounds(name: str, low: float | int | None, high: float | int | None) -> None:
    if low is not None and high is not None and low > high:
        raise ValueError(f"{name}_min ({low}) cannot be greater than {name}_max ({high})")


class ModelQuery(BaseModel):
    """Validated query parameters shared between REST API and MCP tools."""

    query: str | None = Field(
        default=None,
        description=(
            "Name/slug search (case-insensitive; punctuation ignored except decimal points; "
            "whole numeric spans; comma = OR; leading '-' excludes)."
        ),
    )
    ids: list[str] = Field(
        default_factory=list,
        description="Restrict results to exact OpenRouter model IDs.",
    )
    creators: list[str] = Field(
        default_factory=list,
        description="Filter by creator display label or raw author slug (case-insensitive, OR across values).",
    )
    input_modalities: list[InputModality] = Field(
        default_factory=list,
        description="Model must support every listed input modality.",
    )
    output_modalities: list[OutputModality] = Field(
        default_factory=list,
        description="Model must support every listed output modality.",
    )
    open_weights: bool | None = Field(
        default=None,
        description="True for open-weights models only, False for closed-weights only, null for any.",
    )

    intelligence_min: float | None = Field(
        default=None, description="Minimum Artificial Analysis intelligence index."
    )
    intelligence_max: float | None = Field(
        default=None, description="Maximum Artificial Analysis intelligence index."
    )
    coding_min: float | None = Field(
        default=None, description="Minimum blended coding benchmark score."
    )
    coding_max: float | None = Field(
        default=None, description="Maximum blended coding benchmark score."
    )
    progress_min: float | None = Field(
        default=None, description="Minimum Artificial Analysis Progress Index v1."
    )
    progress_max: float | None = Field(
        default=None, description="Maximum Artificial Analysis Progress Index v1."
    )
    context_length_min: int | None = Field(
        default=None, ge=0, description="Minimum context window in tokens."
    )
    context_length_max: int | None = Field(
        default=None, ge=0, description="Maximum context window in tokens."
    )
    parameters_b_min: float | None = Field(
        default=None, ge=0, description="Minimum parameter size in billions."
    )
    parameters_b_max: float | None = Field(
        default=None, ge=0, description="Maximum parameter size in billions."
    )
    pricing_input_min: float | None = Field(
        default=None, ge=0, description="Minimum listed input $/1M tokens."
    )
    pricing_input_max: float | None = Field(
        default=None, ge=0, description="Maximum listed input $/1M tokens."
    )
    pricing_output_min: float | None = Field(
        default=None, ge=0, description="Minimum listed output $/1M tokens."
    )
    pricing_output_max: float | None = Field(
        default=None, ge=0, description="Maximum listed output $/1M tokens."
    )
    throughput_min: float | None = Field(
        default=None, ge=0, description="Minimum p50 throughput (tokens/sec)."
    )
    throughput_max: float | None = Field(
        default=None, ge=0, description="Maximum p50 throughput (tokens/sec)."
    )
    latency_ms_min: float | None = Field(
        default=None, ge=0, description="Minimum p50 time-to-first-token (ms)."
    )
    latency_ms_max: float | None = Field(
        default=None, ge=0, description="Maximum p50 time-to-first-token (ms)."
    )

    created_after: str | int | float | None = Field(
        default=None,
        description="Minimum model creation date (ISO-8601 date/datetime or epoch ms).",
    )
    created_before: str | int | float | None = Field(
        default=None,
        description="Maximum model creation date (ISO-8601 date/datetime or epoch ms).",
    )
    knowledge_cutoff_after: str | int | float | None = Field(
        default=None,
        description="Minimum knowledge cutoff date (ISO-8601 date/datetime or epoch ms).",
    )
    knowledge_cutoff_before: str | int | float | None = Field(
        default=None,
        description="Maximum knowledge cutoff date (ISO-8601 date/datetime or epoch ms).",
    )

    tokens_millions: float | None = Field(
        default=None,
        gt=0,
        description="Workload size in millions of tokens for computing 90/10 blended usage_cost (USD).",
    )
    usage_cost_min: float | None = Field(
        default=None,
        ge=0,
        description="Minimum usage_cost in USD (requires tokens_millions).",
    )
    usage_cost_max: float | None = Field(
        default=None,
        ge=0,
        description="Maximum usage_cost in USD (requires tokens_millions).",
    )

    include_missing: bool = Field(
        default=True,
        description="When True, models missing a value for an active filter are kept; when False, dropped.",
    )
    sort: str | None = Field(
        default=None,
        description=(
            "Comma-separated field:direction list (e.g. 'intelligence:desc,pricing_input:asc'), "
            "or 'none' for unsorted. Default: 'intelligence:desc'. Missing values always sort last."
        ),
    )
    limit: int = Field(default=50, ge=1, le=500, description="Maximum models to return (1–500).")
    offset: int = Field(default=0, ge=0, description="Number of matching models to skip.")

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> ModelQuery:
        _check_bounds("intelligence", self.intelligence_min, self.intelligence_max)
        _check_bounds("coding", self.coding_min, self.coding_max)
        _check_bounds("progress", self.progress_min, self.progress_max)
        _check_bounds("context_length", self.context_length_min, self.context_length_max)
        _check_bounds("parameters_b", self.parameters_b_min, self.parameters_b_max)
        _check_bounds("pricing_input", self.pricing_input_min, self.pricing_input_max)
        _check_bounds("pricing_output", self.pricing_output_min, self.pricing_output_max)
        _check_bounds("throughput", self.throughput_min, self.throughput_max)
        _check_bounds("latency_ms", self.latency_ms_min, self.latency_ms_max)
        _check_bounds("usage_cost", self.usage_cost_min, self.usage_cost_max)

        if (
            self.usage_cost_min is not None or self.usage_cost_max is not None
        ) and self.tokens_millions is None:
            raise ValueError(
                "tokens_millions must be provided when filtering by usage_cost_min or usage_cost_max"
            )

        created_after_ms = parse_timestamp_ms(self.created_after, end_of_day_for_date_only=False)
        created_before_ms = parse_timestamp_ms(self.created_before, end_of_day_for_date_only=True)
        if (
            created_after_ms is not None
            and created_before_ms is not None
            and created_after_ms > created_before_ms
        ):
            raise ValueError("created_after cannot be after created_before")

        cutoff_after_ms = parse_timestamp_ms(
            self.knowledge_cutoff_after, end_of_day_for_date_only=False
        )
        cutoff_before_ms = parse_timestamp_ms(
            self.knowledge_cutoff_before, end_of_day_for_date_only=True
        )
        if (
            cutoff_after_ms is not None
            and cutoff_before_ms is not None
            and cutoff_after_ms > cutoff_before_ms
        ):
            raise ValueError("knowledge_cutoff_after cannot be after knowledge_cutoff_before")

        specs = parse_sort_spec(self.sort)
        if any(spec.field == "usage_cost" for spec in specs) and self.tokens_millions is None:
            raise ValueError("tokens_millions must be provided when sorting by usage_cost")

        return self


class ProviderEndpointView(BaseModel):
    """Per-provider endpoint pricing, speed percentiles, and status for a model."""

    id: str = Field(description="Endpoint primary key '{model_id}|{tag}'")
    model_id: str = Field(description="OpenRouter model ID")
    provider_name: str = Field(description="Provider display name")
    tag: str = Field(description="OpenRouter provider routing tag")
    name: str = Field(description="Endpoint display name")
    is_selected: bool = Field(
        description="True when this endpoint is the model's chosen default provider for summary pricing and speed"
    )

    pricing_input: float | None = Field(default=None, description="Listed input $/1M tokens")
    pricing_output: float | None = Field(default=None, description="Listed output $/1M tokens")
    pricing_discount: float | None = Field(
        default=None, description="Fractional discount off listed price"
    )
    blended_price_per_m: float | None = Field(
        default=None,
        description="Listed 90/10 input/output blended $/1M tokens used for provider selection",
    )

    throughput_p50: float | None = Field(
        default=None, description="Median throughput (tok/s, last 30m)"
    )
    throughput_p75: float | None = Field(
        default=None, description="75th percentile throughput (tok/s, last 30m)"
    )
    throughput_p90: float | None = Field(
        default=None, description="90th percentile throughput (tok/s, last 30m)"
    )
    throughput_p99: float | None = Field(
        default=None, description="99th percentile throughput (tok/s, last 30m)"
    )

    latency_p50: float | None = Field(
        default=None, description="Median time-to-first-token (ms, last 30m)"
    )
    latency_p75: float | None = Field(
        default=None, description="75th percentile time-to-first-token (ms, last 30m)"
    )
    latency_p90: float | None = Field(
        default=None, description="90th percentile time-to-first-token (ms, last 30m)"
    )
    latency_p99: float | None = Field(
        default=None, description="99th percentile time-to-first-token (ms, last 30m)"
    )

    status: int | None = Field(default=None, description="OpenRouter endpoint status code")
    uptime_last_30m: float | None = Field(
        default=None, description="Endpoint uptime percentage over last 30m"
    )
    quantization: str | None = Field(
        default=None, description="Reported quantization (e.g. fp8, bf16)"
    )
    context_length: int | None = Field(
        default=None, description="Endpoint-specific context window in tokens"
    )


class ModelRecord(BaseModel):
    """Public model record with computed creator_label, optional usage_cost, and active sort rank."""

    id: str = Field(description="OpenRouter model ID (e.g. 'openai/gpt-4o')")
    name: str | None = Field(default=None, description="Display name")
    creator: str | None = Field(default=None, description="Raw author slug from OpenRouter ID")
    creator_label: str = Field(
        description="Human-readable creator name used in UI and creator filters"
    )
    description: str | None = Field(default=None, description="Model description")

    created: float | None = Field(
        default=None, description="Release/creation timestamp in epoch milliseconds"
    )
    knowledge_cutoff: float | None = Field(
        default=None, description="Knowledge cutoff timestamp in epoch milliseconds"
    )
    context_length: int | None = Field(default=None, description="Context window length in tokens")

    url_openrouter: str | None = Field(default=None, description="OpenRouter model page URL")
    url_artificial_analysis: str | None = Field(
        default=None, description="Matched Artificial Analysis page URL"
    )

    input_modalities: list[InputModality] = Field(description="Supported input modalities")
    output_modalities: list[OutputModality] = Field(description="Supported output modalities")

    pricing_input: float | None = Field(
        default=None, description="Chosen provider listed input $/1M tokens"
    )
    pricing_output: float | None = Field(
        default=None, description="Chosen provider listed output $/1M tokens"
    )
    selected_provider: str | None = Field(
        default=None, description="Chosen provider for listed price and speed"
    )
    usage_cost: float | None = Field(
        default=None,
        description="Estimated USD cost for tokens_millions at the 90/10 input/output blend (null if not requested)",
    )

    throughput: float | None = Field(
        default=None, description="Chosen provider p50 output tokens/sec (last 30m)"
    )
    latency_ms: float | None = Field(
        default=None, description="Chosen provider p50 time-to-first-token in ms"
    )

    benchmark_or_intelligence_index: float | None = Field(
        default=None,
        description="Artificial Analysis intelligence index embedded in OpenRouter catalog",
    )
    benchmark_coding: float | None = Field(
        default=None,
        description="Blended coding score: 60% FrontierCode 2.0 + 40% Terminal-Bench 4.1",
    )
    benchmark_coding_frontier: float | None = Field(
        default=None, description="FrontierCode 2.0 score (%)"
    )
    benchmark_coding_terminal: float | None = Field(
        default=None, description="Terminal-Bench 4.1 score (%)"
    )
    benchmark_progress: float | None = Field(
        default=None,
        description=(
            "Artificial Analysis Progress Index v1. One scale across benchmark "
            "generations. The release at its best measured effort. Anchored at "
            "o3-mini (high) = 220 and GPT-5.5 (xhigh) = 320."
        ),
    )

    is_open_weights: bool | None = Field(
        default=None, description="Whether model weights are openly available"
    )
    parameters_b: float | None = Field(
        default=None, description="Parameter count in billions (e.g. 70.0)"
    )

    rank: int | None = Field(
        default=None,
        description="1-based rank in the full filtered & sorted result set (null when sort='none' or single lookup)",
    )


class ModelDetailResponse(ModelRecord):
    """Single model record including all persisted per-provider endpoints."""

    providers: list[ProviderEndpointView] = Field(
        default_factory=list,
        description="All persisted OpenRouter provider endpoints for this model",
    )


class ModelSearchResponse(BaseModel):
    """Paginated result of a model search/filter/sort query."""

    total: int = Field(description="Total models matching the active filters")
    limit: int = Field(description="Page size requested")
    offset: int = Field(description="Pagination offset requested")
    has_more: bool = Field(
        description="True when additional matching models exist beyond offset + len(items)"
    )
    sort: str = Field(description="Effective canonical sort applied (or 'none')")
    tokens_millions: float | None = Field(
        default=None,
        description="Workload token count in millions used to compute usage_cost, when provided",
    )
    items: list[ModelRecord] = Field(description="Matching models for the requested page")


class ModelProvidersResponse(BaseModel):
    """All persisted provider endpoints for one model."""

    model_id: str = Field(description="OpenRouter model ID")
    model_name: str | None = Field(default=None, description="Model display name")
    selected_provider: str | None = Field(
        default=None, description="Selected default provider name"
    )
    total: int = Field(description="Number of provider endpoints")
    providers: list[ProviderEndpointView] = Field(
        description="Provider endpoints ordered by selection rank"
    )


class ModelCompareItem(ModelRecord):
    """One model entry in a side-by-side comparison."""

    providers: list[ProviderEndpointView] | None = Field(
        default=None,
        description="Provider endpoints when include_providers=true",
    )


class ModelCompareResponse(BaseModel):
    """Side-by-side comparison of requested models."""

    requested_ids: list[str] = Field(
        description="Deduplicated model IDs requested, in request order"
    )
    not_found_ids: list[str] = Field(description="Requested IDs not present in the current catalog")
    tokens_millions: float | None = Field(
        default=None,
        description="Workload token count in millions used to compute usage_cost, when provided",
    )
    models: list[ModelCompareItem] = Field(description="Matched models in requested order")


class NumericRange(BaseModel):
    """Observed minimum and maximum values across the catalog."""

    min: float
    max: float


class CreatorFacet(BaseModel):
    """Creator display label, underlying author slugs, and model count."""

    label: str = Field(description="Human-readable creator label")
    slugs: list[str] = Field(description="Underlying OpenRouter author slugs mapped to this label")
    count: int = Field(description="Number of catalog models from this creator")


class FilterRanges(BaseModel):
    """Live observed min/max bounds for all numeric and date filter dimensions."""

    intelligence: NumericRange | None = None
    coding: NumericRange | None = None
    progress: NumericRange | None = None
    context_length: NumericRange | None = None
    parameters_b: NumericRange | None = None
    pricing_input: NumericRange | None = None
    pricing_output: NumericRange | None = None
    throughput: NumericRange | None = None
    latency_ms: NumericRange | None = None
    created: NumericRange | None = None
    knowledge_cutoff: NumericRange | None = None


class FilterFacetsResponse(BaseModel):
    """Live filter options, observed data ranges, and supported sort fields."""

    total_models: int = Field(description="Total models currently in the catalog")
    creators: list[CreatorFacet] = Field(
        description="Available creators sorted alphabetically by label"
    )
    input_modalities: list[InputModality] = Field(description="Supported input modality values")
    output_modalities: list[OutputModality] = Field(description="Supported output modality values")
    ranges: FilterRanges = Field(description="Observed min/max bounds across catalog models")
    sort_fields: list[str] = Field(description="Valid canonical sort field names")


class RateLimitSummary(BaseModel):
    """Public rate limit configuration summary."""

    requests_per_minute: int
    burst: int


class PublicMetaResponse(BaseModel):
    """Public catalog metadata, freshness, counts, and metric definitions."""

    api_version: str = Field(default="v1", description="Public API version")
    database_ready: bool = Field(description="True when the live SQLite model catalog exists")
    refresh_in_progress: bool = Field(
        description="True while a background refresh is rebuilding the catalog"
    )
    last_refresh_at: str | None = Field(
        description="ISO-8601 UTC timestamp of the last successful catalog refresh"
    )
    total_models: int = Field(description="Total models currently served")
    total_provider_endpoints: int = Field(
        description="Total per-provider endpoint rows currently served"
    )
    coding_benchmark_formula: str = Field(default=CODING_BENCHMARK_FORMULA)
    usage_cost_formula: str = Field(default=USAGE_COST_FORMULA)
    rate_limit: RateLimitSummary | None = Field(
        default=None, description="Active per-IP rate limit for this surface"
    )


def _passes_range(
    value: float | int | None,
    minimum: float | int | None,
    maximum: float | int | None,
    include_missing: bool,
) -> bool:
    if minimum is None and maximum is None:
        return True
    if value is None:
        return include_missing
    if minimum is not None and value < minimum:
        return False
    if maximum is not None and value > maximum:
        return False
    return True


def _endpoint_sort_key(
    endpoint: ModelProviderEndpoint, selected_id: str | None
) -> tuple[int, float, float, float]:
    is_selected_rank = 0 if endpoint.id == selected_id else 1
    if endpoint.pricing_input is not None and endpoint.pricing_output is not None:
        blended = INPUT_WEIGHT * endpoint.pricing_input + OUTPUT_WEIGHT * endpoint.pricing_output
    else:
        blended = math.inf
    latency = endpoint.latency_p50 if endpoint.latency_p50 is not None else math.inf
    throughput = endpoint.throughput_p50 if endpoint.throughput_p50 is not None else -math.inf
    return (is_selected_rank, blended, latency, -throughput)


def build_provider_views(
    endpoints: tuple[ModelProviderEndpoint, ...],
) -> list[ProviderEndpointView]:
    """Convert and sort persisted provider endpoints for a model, tagging the chosen provider."""
    if not endpoints:
        return []
    chosen = choose_provider(list(endpoints))
    selected_id = chosen.id if chosen is not None else None
    ordered = sorted(endpoints, key=lambda ep: _endpoint_sort_key(ep, selected_id))
    views: list[ProviderEndpointView] = []
    for ep in ordered:
        blended = (
            INPUT_WEIGHT * ep.pricing_input + OUTPUT_WEIGHT * ep.pricing_output
            if ep.pricing_input is not None and ep.pricing_output is not None
            else None
        )
        views.append(
            ProviderEndpointView(
                id=ep.id,
                model_id=ep.model_id,
                provider_name=ep.provider_name,
                tag=ep.tag,
                name=ep.name,
                is_selected=(ep.id == selected_id),
                pricing_input=ep.pricing_input,
                pricing_output=ep.pricing_output,
                pricing_discount=ep.pricing_discount,
                blended_price_per_m=blended,
                throughput_p50=ep.throughput_p50,
                throughput_p75=ep.throughput_p75,
                throughput_p90=ep.throughput_p90,
                throughput_p99=ep.throughput_p99,
                latency_p50=ep.latency_p50,
                latency_p75=ep.latency_p75,
                latency_p90=ep.latency_p90,
                latency_p99=ep.latency_p99,
                status=ep.status,
                uptime_last_30m=ep.uptime_last_30m,
                quantization=ep.quantization,
                context_length=ep.context_length,
            )
        )
    return views


def _to_model_record(
    model: CombinedModel,
    *,
    tokens_millions: float | None = None,
    rank: int | None = None,
) -> ModelRecord:
    return ModelRecord(
        id=model.id,
        name=model.name,
        creator=model.creator,
        creator_label=creator_label(model.creator, model.name),
        description=model.description,
        created=model.created,
        knowledge_cutoff=model.knowledge_cutoff,
        context_length=model.context_length,
        url_openrouter=model.url_openrouter,
        url_artificial_analysis=model.url_artificial_analysis,
        input_modalities=list(model.input_modalities),
        output_modalities=list(model.output_modalities),
        pricing_input=model.pricing_input,
        pricing_output=model.pricing_output,
        selected_provider=model.selected_provider,
        usage_cost=compute_usage_cost(tokens_millions, model.pricing_input, model.pricing_output),
        throughput=model.throughput,
        latency_ms=model.latency_ms,
        benchmark_or_intelligence_index=model.benchmark_or_intelligence_index,
        benchmark_coding=model.benchmark_coding,
        benchmark_coding_frontier=model.benchmark_coding_frontier,
        benchmark_coding_terminal=model.benchmark_coding_terminal,
        benchmark_progress=model.benchmark_progress,
        is_open_weights=model.is_open_weights,
        parameters_b=model.parameters_b,
        rank=rank,
    )


def _sort_value(
    model: CombinedModel, field: str, tokens_millions: float | None
) -> str | float | int | None:
    if field == "intelligence":
        return model.benchmark_or_intelligence_index
    if field == "coding":
        return model.benchmark_coding
    if field == "progress":
        return model.benchmark_progress
    if field == "name":
        return model.name.casefold() if model.name is not None else None
    if field == "creator":
        label = creator_label(model.creator, model.name)
        return label.casefold() if label else None
    if field == "open_weights":
        if model.is_open_weights is None:
            return None
        return 1 if model.is_open_weights else 0
    if field == "size":
        return model.parameters_b
    if field == "context_length":
        return model.context_length
    if field == "usage_cost":
        return compute_usage_cost(tokens_millions, model.pricing_input, model.pricing_output)
    if field == "pricing_input":
        return model.pricing_input
    if field == "pricing_output":
        return model.pricing_output
    if field == "throughput":
        return model.throughput
    if field == "latency_ms":
        return model.latency_ms
    if field == "created":
        return model.created
    if field == "knowledge_cutoff":
        return model.knowledge_cutoff
    return None


def _sort_models(
    models: list[CombinedModel],
    specs: list[SortSpec],
    tokens_millions: float | None,
) -> list[CombinedModel]:
    """Stable multi-key sort where missing values always appear last."""
    ordered = list(models)
    for spec in reversed(specs):
        present: list[tuple[str | float | int, CombinedModel]] = []
        missing: list[CombinedModel] = []
        for model in ordered:
            val = _sort_value(model, spec.field, tokens_millions)
            if val is None:
                missing.append(model)
            else:
                present.append((val, model))
        present.sort(key=lambda pair: pair[0], reverse=(spec.direction == "desc"))
        ordered = [model for _, model in present] + missing
    return ordered


def search_models(snapshot: CatalogSnapshot, query: ModelQuery) -> ModelSearchResponse:
    """Filter, sort, rank, and paginate models from ``snapshot``."""
    include_missing = query.include_missing
    wanted_ids = {item.strip() for item in query.ids if item.strip()}
    wanted_creators = {item.strip().casefold() for item in query.creators if item.strip()}
    req_in = set(query.input_modalities)
    req_out = set(query.output_modalities)

    created_after_ms = parse_timestamp_ms(query.created_after, end_of_day_for_date_only=False)
    created_before_ms = parse_timestamp_ms(query.created_before, end_of_day_for_date_only=True)
    cutoff_after_ms = parse_timestamp_ms(
        query.knowledge_cutoff_after, end_of_day_for_date_only=False
    )
    cutoff_before_ms = parse_timestamp_ms(
        query.knowledge_cutoff_before, end_of_day_for_date_only=True
    )

    filtered: list[CombinedModel] = []
    for model in snapshot.models:
        if wanted_ids and model.id not in wanted_ids:
            continue

        if query.open_weights is not None:
            if model.is_open_weights is None:
                if not include_missing:
                    continue
            elif model.is_open_weights is not query.open_weights:
                continue

        if not passes_name_query(model.name, model.id, query.query, include_missing):
            continue

        if wanted_creators:
            label = creator_label(model.creator, model.name)
            slug = model.creator or ""
            if not label and not slug:
                if not include_missing:
                    continue
            elif label.casefold() not in wanted_creators and slug.casefold() not in wanted_creators:
                continue

        if req_in and not req_in.issubset(model.input_modalities):
            continue
        if req_out and not req_out.issubset(model.output_modalities):
            continue

        if not _passes_range(
            model.benchmark_or_intelligence_index,
            query.intelligence_min,
            query.intelligence_max,
            include_missing,
        ):
            continue
        if not _passes_range(
            model.benchmark_coding, query.coding_min, query.coding_max, include_missing
        ):
            continue
        if not _passes_range(
            model.benchmark_progress, query.progress_min, query.progress_max, include_missing
        ):
            continue
        if not _passes_range(
            model.context_length,
            query.context_length_min,
            query.context_length_max,
            include_missing,
        ):
            continue
        if not _passes_range(
            model.parameters_b, query.parameters_b_min, query.parameters_b_max, include_missing
        ):
            continue
        if not _passes_range(
            model.pricing_input, query.pricing_input_min, query.pricing_input_max, include_missing
        ):
            continue
        if not _passes_range(
            model.pricing_output,
            query.pricing_output_min,
            query.pricing_output_max,
            include_missing,
        ):
            continue
        if not _passes_range(
            model.throughput, query.throughput_min, query.throughput_max, include_missing
        ):
            continue
        if not _passes_range(
            model.latency_ms, query.latency_ms_min, query.latency_ms_max, include_missing
        ):
            continue
        if not _passes_range(model.created, created_after_ms, created_before_ms, include_missing):
            continue
        if not _passes_range(
            model.knowledge_cutoff, cutoff_after_ms, cutoff_before_ms, include_missing
        ):
            continue

        if query.usage_cost_min is not None or query.usage_cost_max is not None:
            cost = compute_usage_cost(
                query.tokens_millions, model.pricing_input, model.pricing_output
            )
            if not _passes_range(cost, query.usage_cost_min, query.usage_cost_max, include_missing):
                continue

        filtered.append(model)

    sort_specs = parse_sort_spec(query.sort)
    ordered = _sort_models(filtered, sort_specs, query.tokens_millions) if sort_specs else filtered

    total = len(ordered)
    page = ordered[query.offset : query.offset + query.limit]
    has_more = (query.offset + len(page)) < total

    items = [
        _to_model_record(
            model,
            tokens_millions=query.tokens_millions,
            rank=(query.offset + idx + 1) if sort_specs else None,
        )
        for idx, model in enumerate(page)
    ]

    return ModelSearchResponse(
        total=total,
        limit=query.limit,
        offset=query.offset,
        has_more=has_more,
        sort=format_sort_specs(sort_specs),
        tokens_millions=query.tokens_millions,
        items=items,
    )


def get_model_detail(
    snapshot: CatalogSnapshot,
    model_id: str,
    *,
    tokens_millions: float | None = None,
) -> ModelDetailResponse | None:
    """Return full model detail including all provider endpoints, or None when not found."""
    model = snapshot.models_by_id.get(model_id)
    if model is None:
        return None
    record = _to_model_record(model, tokens_millions=tokens_millions, rank=None)
    providers = build_provider_views(snapshot.endpoints_by_model_id.get(model_id, ()))
    return ModelDetailResponse(**record.model_dump(), providers=providers)


def get_model_providers(snapshot: CatalogSnapshot, model_id: str) -> ModelProvidersResponse | None:
    """Return all provider endpoints for a model, or None when the model does not exist."""
    model = snapshot.models_by_id.get(model_id)
    if model is None:
        return None
    providers = build_provider_views(snapshot.endpoints_by_model_id.get(model_id, ()))
    return ModelProvidersResponse(
        model_id=model.id,
        model_name=model.name,
        selected_provider=model.selected_provider,
        total=len(providers),
        providers=providers,
    )


def compare_models(
    snapshot: CatalogSnapshot,
    model_ids: list[str],
    *,
    tokens_millions: float | None = None,
    include_providers: bool = False,
) -> ModelCompareResponse:
    """Compare up to ``MAX_COMPARE_MODELS`` models side-by-side by OpenRouter ID."""
    deduped: list[str] = []
    seen: set[str] = set()
    for raw in model_ids:
        cleaned = raw.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        deduped.append(cleaned)

    if not deduped:
        raise ValueError("At least one model ID is required")
    if len(deduped) > MAX_COMPARE_MODELS:
        raise ValueError(f"At most {MAX_COMPARE_MODELS} models can be compared at once")

    matched: list[ModelCompareItem] = []
    not_found: list[str] = []
    for model_id in deduped:
        model = snapshot.models_by_id.get(model_id)
        if model is None:
            not_found.append(model_id)
            continue
        record = _to_model_record(model, tokens_millions=tokens_millions, rank=None)
        providers = (
            build_provider_views(snapshot.endpoints_by_model_id.get(model_id, ()))
            if include_providers
            else None
        )
        matched.append(ModelCompareItem(**record.model_dump(), providers=providers))

    return ModelCompareResponse(
        requested_ids=deduped,
        not_found_ids=not_found,
        tokens_millions=tokens_millions,
        models=matched,
    )


def _min_max(values: list[float | int | None]) -> NumericRange | None:
    present = [float(v) for v in values if v is not None]
    if not present:
        return None
    return NumericRange(min=min(present), max=max(present))


def get_filter_facets(snapshot: CatalogSnapshot) -> FilterFacetsResponse:
    """Return available creators, modalities, observed ranges, and sort fields."""
    models = snapshot.models
    label_counts: Counter[str] = Counter()
    label_slugs: dict[str, set[str]] = {}
    for model in models:
        label = creator_label(model.creator, model.name)
        if not label:
            continue
        label_counts[label] += 1
        if model.creator:
            label_slugs.setdefault(label, set()).add(model.creator)

    creators = [
        CreatorFacet(
            label=label,
            slugs=sorted(label_slugs.get(label, set())),
            count=label_counts[label],
        )
        for label in sorted(label_counts, key=str.casefold)
    ]

    ranges = FilterRanges(
        intelligence=_min_max([m.benchmark_or_intelligence_index for m in models]),
        coding=_min_max([m.benchmark_coding for m in models]),
        progress=_min_max([m.benchmark_progress for m in models]),
        context_length=_min_max([m.context_length for m in models]),
        parameters_b=_min_max([m.parameters_b for m in models]),
        pricing_input=_min_max([m.pricing_input for m in models]),
        pricing_output=_min_max([m.pricing_output for m in models]),
        throughput=_min_max([m.throughput for m in models]),
        latency_ms=_min_max([m.latency_ms for m in models]),
        created=_min_max([m.created for m in models]),
        knowledge_cutoff=_min_max([m.knowledge_cutoff for m in models]),
    )

    return FilterFacetsResponse(
        total_models=len(models),
        creators=creators,
        input_modalities=list(INPUT_MODALITY_ORDER),
        output_modalities=list(OUTPUT_MODALITY_ORDER),
        ranges=ranges,
        sort_fields=list(CANONICAL_SORT_FIELDS),
    )


def get_public_meta(
    snapshot: CatalogSnapshot,
    *,
    database_ready: bool,
    refresh_in_progress: bool,
    last_refresh_at: str | None,
    rate_limit: RateLimitSummary | None = None,
) -> PublicMetaResponse:
    """Build public-safe catalog metadata and metric definitions."""
    return PublicMetaResponse(
        api_version="v1",
        database_ready=database_ready,
        refresh_in_progress=refresh_in_progress,
        last_refresh_at=last_refresh_at,
        total_models=len(snapshot.models),
        total_provider_endpoints=snapshot.total_provider_endpoints,
        rate_limit=rate_limit,
    )
