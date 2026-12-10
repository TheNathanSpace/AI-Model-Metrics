"""In-memory proxy-aware token-bucket rate limiter for public API and MCP endpoints."""

from __future__ import annotations

import ipaddress
import json
import logging
import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

DEFAULT_PUBLIC_API_RPM = 60
DEFAULT_PUBLIC_API_BURST = 20
DEFAULT_MCP_RPM = 30
DEFAULT_MCP_BURST = 15

_STALE_BUCKET_SECONDS = 120.0
_MAX_TRACKED_KEYS = 10_000
_GLOBAL_MULTIPLIER = 10


def read_rate_limit_per_minute(env_var: str, default: int) -> int:
    """Read an optional positive integer requests-per-minute limit from the environment."""
    raw = (os.environ.get(env_var) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{env_var} must be an integer: {raw}") from exc
    if value < 1:
        raise ValueError(f"{env_var} must be >= 1: {value}")
    return value


def effective_burst(requests_per_minute: int, default_burst: int) -> int:
    """Cap burst capacity so small RPM overrides are never exceeded by a larger default burst."""
    return max(1, min(default_burst, requests_per_minute))


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of one rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
    retry_after_seconds: int


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class TokenBucketRateLimiter:
    """Thread-safe per-IP token-bucket rate limiter with bounded memory and a global ceiling."""

    def __init__(
        self,
        *,
        requests_per_minute: int,
        burst: int,
        global_multiplier: int = _GLOBAL_MULTIPLIER,
        max_tracked_keys: int = _MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if requests_per_minute < 1:
            raise ValueError("requests_per_minute must be >= 1")
        if burst < 1:
            raise ValueError("burst must be >= 1")

        self.requests_per_minute = requests_per_minute
        self.burst = effective_burst(requests_per_minute, burst)
        self._rate_per_sec = requests_per_minute / 60.0
        self._global_burst = float(self.burst * max(1, global_multiplier))
        self._global_rate_per_sec = self._rate_per_sec * max(1, global_multiplier)
        self._max_tracked_keys = max(1, max_tracked_keys)
        self._clock = clock

        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = {}
        self._global_bucket = _Bucket(tokens=self._global_burst, last_refill=clock())

    def _refill(self, bucket: _Bucket, now: float, rate: float, capacity: float) -> None:
        elapsed = max(0.0, now - bucket.last_refill)
        if elapsed > 0:
            bucket.tokens = min(capacity, bucket.tokens + elapsed * rate)
            bucket.last_refill = now

    def _evict_if_needed(self, now: float) -> None:
        if len(self._buckets) < self._max_tracked_keys:
            return
        stale_cutoff = now - _STALE_BUCKET_SECONDS
        stale_keys = [
            key for key, bucket in self._buckets.items() if bucket.last_refill < stale_cutoff
        ]
        for key in stale_keys:
            self._buckets.pop(key, None)
        if len(self._buckets) >= self._max_tracked_keys:
            # Drop the oldest half so memory stays strictly bounded under IP-spoofing floods.
            ordered = sorted(self._buckets.items(), key=lambda item: item[1].last_refill)
            drop_count = max(1, len(ordered) // 2)
            for key, _ in ordered[:drop_count]:
                self._buckets.pop(key, None)

    def check(self, key: str) -> RateLimitDecision:
        """Consume one token for ``key`` if allowed, returning rate-limit metadata."""
        now = self._clock()
        capacity = float(self.burst)

        with self._lock:
            self._refill(self._global_bucket, now, self._global_rate_per_sec, self._global_burst)
            if self._global_bucket.tokens < 1.0:
                wait_sec = max(
                    1, math.ceil((1.0 - self._global_bucket.tokens) / self._global_rate_per_sec)
                )
                return RateLimitDecision(
                    allowed=False,
                    limit=self.requests_per_minute,
                    remaining=0,
                    reset_seconds=wait_sec,
                    retry_after_seconds=wait_sec,
                )

            bucket = self._buckets.get(key)
            if bucket is None:
                self._evict_if_needed(now)
                bucket = _Bucket(tokens=capacity, last_refill=now)
                self._buckets[key] = bucket
            else:
                self._refill(bucket, now, self._rate_per_sec, capacity)

            if bucket.tokens < 1.0:
                wait_sec = max(1, math.ceil((1.0 - bucket.tokens) / self._rate_per_sec))
                return RateLimitDecision(
                    allowed=False,
                    limit=self.requests_per_minute,
                    remaining=0,
                    reset_seconds=wait_sec,
                    retry_after_seconds=wait_sec,
                )

            bucket.tokens -= 1.0
            self._global_bucket.tokens -= 1.0
            remaining = max(0, int(bucket.tokens))
            deficit = max(0.0, capacity - bucket.tokens)
            reset_sec = math.ceil(deficit / self._rate_per_sec) if deficit > 0 else 0
            return RateLimitDecision(
                allowed=True,
                limit=self.requests_per_minute,
                remaining=remaining,
                reset_seconds=reset_sec,
                retry_after_seconds=0,
            )


def _is_loopback_ip(value: str) -> bool:
    if value.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False


def extract_client_ip(scope: Scope) -> str:
    """Resolve client IP behind Next.js loopback rewrite and common reverse proxies."""
    header_map: dict[bytes, bytes] = {}
    for raw_name, raw_value in scope.get("headers", ()):
        name = raw_name.lower()
        if name not in header_map:
            header_map[name] = raw_value

    for header_name in (b"cf-connecting-ip", b"x-real-ip"):
        raw = header_map.get(header_name)
        if raw:
            candidate = raw.decode("latin-1").strip()
            if candidate:
                return candidate

    forwarded = header_map.get(b"x-forwarded-for")
    if forwarded:
        entries = [part.strip() for part in forwarded.decode("latin-1").split(",") if part.strip()]
        for candidate in reversed(entries):
            if not _is_loopback_ip(candidate):
                return candidate
        if entries:
            return entries[-1]

    client = scope.get("client")
    if client and isinstance(client, tuple | list) and client[0]:
        return str(client[0])
    return "unknown"


class RateLimitMiddleware:
    """Pure ASGI rate-limiting middleware compatible with streaming and SSE responses."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        limiter: TokenBucketRateLimiter,
        scope_label: str,
        cors_allow_origin: str | None = None,
    ) -> None:
        self.app = app
        self.limiter = limiter
        self.scope_label = scope_label
        self.cors_allow_origin = cors_allow_origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if scope.get("method", "").upper() == "OPTIONS":
            await self.app(scope, receive, send)
            return

        client_ip = extract_client_ip(scope)
        decision = self.limiter.check(client_ip)

        rate_headers: list[tuple[bytes, bytes]] = [
            (b"x-ratelimit-limit", str(decision.limit).encode("ascii")),
            (b"x-ratelimit-remaining", str(decision.remaining).encode("ascii")),
            (b"x-ratelimit-reset", str(decision.reset_seconds).encode("ascii")),
        ]

        if not decision.allowed:
            logger.warning(
                "Rate limit exceeded for %s client=%s path=%s retry_after=%ss",
                self.scope_label,
                client_ip,
                scope.get("path", ""),
                decision.retry_after_seconds,
            )
            body = json.dumps(
                {
                    "detail": (
                        f"Rate limit exceeded ({decision.limit} requests/minute). "
                        f"Retry after {decision.retry_after_seconds} seconds."
                    ),
                    "retry_after_seconds": decision.retry_after_seconds,
                }
            ).encode("utf-8")
            response_headers: list[tuple[bytes, bytes]] = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"retry-after", str(decision.retry_after_seconds).encode("ascii")),
                *rate_headers,
            ]
            if self.cors_allow_origin:
                response_headers.append(
                    (b"access-control-allow-origin", self.cors_allow_origin.encode("ascii"))
                )
            await send({"type": "http.response.start", "status": 429, "headers": response_headers})
            await send({"type": "http.response.body", "body": body})
            return

        async def send_with_rate_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", ()))
                headers.extend(rate_headers)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_rate_headers)
