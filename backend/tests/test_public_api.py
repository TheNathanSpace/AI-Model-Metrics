import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_query import _make_snapshot

from llm_rankings.api import create_app
from llm_rankings.rate_limit import TokenBucketRateLimiter, extract_client_ip


class RateLimiterUnitTests(unittest.TestCase):
    def test_extract_client_ip_prefers_rightmost_non_loopback_xff(self):
        # Spoofed leftmost XFF entry is ignored in favor of proxy-appended client IP (skipping loopback).
        scope = {
            "headers": [(b"x-forwarded-for", b"1.1.1.1, 203.0.113.5, 127.0.0.1")],
            "client": ("127.0.0.1", 12345),
        }
        self.assertEqual(extract_client_ip(scope), "203.0.113.5")

        cf_scope = {
            "headers": [
                (b"x-forwarded-for", b"1.1.1.1, 203.0.113.5"),
                (b"cf-connecting-ip", b"198.51.100.7"),
            ],
            "client": ("127.0.0.1", 12345),
        }
        self.assertEqual(extract_client_ip(cf_scope), "198.51.100.7")

    def test_token_bucket_refill_and_separate_keys(self):
        now = [100.0]
        limiter = TokenBucketRateLimiter(requests_per_minute=60, burst=2, clock=lambda: now[0])

        d1 = limiter.check("1.2.3.4")
        d2 = limiter.check("1.2.3.4")
        d3 = limiter.check("1.2.3.4")
        self.assertTrue(d1.allowed)
        self.assertTrue(d2.allowed)
        self.assertFalse(d3.allowed)
        self.assertGreaterEqual(d3.retry_after_seconds, 1)

        # Separate IP has its own bucket
        self.assertTrue(limiter.check("5.6.7.8").allowed)

        # Advance 1 second -> 1 token refilled
        now[0] += 1.0
        self.assertTrue(limiter.check("1.2.3.4").allowed)


class PublicApiDisabledTests(unittest.TestCase):
    def test_public_api_disabled_by_default_keeps_internal_ui_working(self):
        snapshot = _make_snapshot()
        app = create_app(enable_public_api=False, enable_mcp=False, run_background_tasks=False)
        with (
            patch("llm_rankings.api.get_all_models", return_value=list(snapshot.models)),
            patch("llm_rankings.api.database_ready", return_value=True),
            patch("llm_rankings.api.is_refresh_in_progress", return_value=False),
            patch("llm_rankings.api.last_refresh_at_iso", return_value="2026-12-09T00:00:00+00:00"),
            patch("llm_rankings.api.last_enrichment_completed_at_iso", return_value=None),
            patch("llm_rankings.api.enrichment_in_progress", return_value=False),
            patch("llm_rankings.api.read_lifetime_cost_usd", return_value=0.0),
            patch("llm_rankings.api.configured_export_base_url", return_value=None),
            patch("llm_rankings.api.read_openrouter_unknown_attributes", return_value=[]),
            patch("llm_rankings.api.read_coding_benchmark_error", return_value=None),
            patch("llm_rankings.api.read_progress_benchmark_error", return_value=None),
            TestClient(app) as client,
        ):
            self.assertEqual(client.get("/v1/models").status_code, 404)
            self.assertEqual(client.get("/v1/docs").status_code, 404)
            self.assertEqual(client.get("/v1/openapi.json").status_code, 404)
            self.assertEqual(client.get("/models").status_code, 200)
            self.assertEqual(client.get("/meta").status_code, 200)
            self.assertEqual(client.get("/health").status_code, 200)


class PublicApiEnabledTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = _make_snapshot()

    def test_full_public_api_surface_and_docs(self):
        app = create_app(
            enable_api_docs=False,
            enable_public_api=True,
            enable_mcp=False,
            public_api_rpm=60,
            run_background_tasks=False,
        )
        with (
            patch("llm_rankings.public_api.get_catalog_snapshot", return_value=self.snapshot),
            patch("llm_rankings.public_api.database_ready", return_value=True),
            patch("llm_rankings.public_api.is_refresh_in_progress", return_value=False),
            patch(
                "llm_rankings.public_api.last_refresh_at_iso",
                return_value="2026-12-09T00:00:00+00:00",
            ),
            TestClient(app) as client,
        ):
            # Internal docs stay disabled when ENABLE_API_DOCS is off, while /v1 docs are served.
            self.assertEqual(client.get("/docs").status_code, 404)
            docs_resp = client.get("/v1/docs", follow_redirects=False)
            self.assertEqual(docs_resp.status_code, 200)
            self.assertIn("'openapi.json'", docs_resp.text)

            # Trailing slashes are normalized with no 307 redirect dropping /api.
            docs_slash = client.get("/v1/docs/", follow_redirects=False)
            self.assertEqual(docs_slash.status_code, 200)
            self.assertIn("'../openapi.json'", docs_slash.text)

            models_slash = client.get("/v1/models/", follow_redirects=False)
            self.assertEqual(models_slash.status_code, 200)
            self.assertEqual(models_slash.json()["total"], 4)

            schema_resp = client.get("/v1/openapi.json")
            self.assertEqual(schema_resp.status_code, 200)
            schema = schema_resp.json()
            self.assertIn("/models", schema["paths"])
            self.assertNotIn("/export", schema["paths"])

            # /v1/meta (include Origin to verify permissive read-only CORS)
            meta = client.get("/v1/meta", headers={"Origin": "https://example.com"})
            self.assertEqual(meta.status_code, 200)
            self.assertEqual(meta.json()["total_models"], 4)
            self.assertEqual(meta.json()["total_provider_endpoints"], 2)
            self.assertIn("x-ratelimit-limit", meta.headers)
            self.assertEqual(meta.headers.get("access-control-allow-origin"), "*")

            # /v1/filters
            filters = client.get("/v1/filters")
            self.assertEqual(filters.status_code, 200)
            self.assertEqual(filters.json()["total_models"], 4)

            # /v1/models search + filter + sort + usage cost
            search = client.get(
                "/v1/models",
                params={
                    "open_weights": "true",
                    "include_missing": "false",
                    "tokens_millions": "10",
                    "sort": "usage_cost:asc",
                },
            )
            self.assertEqual(search.status_code, 200)
            body = search.json()
            self.assertEqual(body["total"], 1)
            self.assertEqual(body["items"][0]["id"], "meta-llama/llama-4-70b")
            self.assertEqual(body["items"][0]["rank"], 1)
            self.assertAlmostEqual(body["items"][0]["usage_cost"], 2.4)

            # Validation error when usage_cost_max lacks tokens_millions
            bad = client.get("/v1/models", params={"usage_cost_max": "5"})
            self.assertEqual(bad.status_code, 422)

            # /v1/models/compare
            comp = client.get(
                "/v1/models/compare",
                params=[
                    ("id", "openai/gpt-5"),
                    ("id", "anthropic/claude-4.1-opus"),
                    ("tokens_millions", "1"),
                ],
            )
            self.assertEqual(comp.status_code, 200)
            self.assertEqual(
                [m["id"] for m in comp.json()["models"]],
                ["openai/gpt-5", "anthropic/claude-4.1-opus"],
            )

            # /v1/models/{model_id}/providers (path with slash and dots)
            providers = client.get("/v1/models/meta-llama/llama-4-70b/providers")
            self.assertEqual(providers.status_code, 200)
            self.assertEqual(providers.json()["total"], 2)
            self.assertEqual(providers.json()["providers"][0]["provider_name"], "DeepInfra")

            # /v1/models/{model_id}
            detail = client.get("/v1/models/anthropic/claude-4.1-opus")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["creator_label"], "Anthropic")

            # 404 on unknown model
            self.assertEqual(client.get("/v1/models/nope/not-real").status_code, 404)

    def test_rate_limiting_enforced_per_ip(self):
        app = create_app(
            enable_public_api=True,
            enable_mcp=False,
            public_api_rpm=2,
            run_background_tasks=False,
        )
        with (
            patch("llm_rankings.public_api.get_catalog_snapshot", return_value=self.snapshot),
            patch("llm_rankings.api.get_all_models", return_value=list(self.snapshot.models)),
            TestClient(app) as client,
        ):
            headers_a = {"X-Forwarded-For": "203.0.113.10"}
            headers_b = {"X-Forwarded-For": "203.0.113.11"}

            self.assertEqual(client.get("/v1/filters", headers=headers_a).status_code, 200)
            self.assertEqual(client.get("/v1/filters", headers=headers_a).status_code, 200)
            blocked = client.get("/v1/filters", headers=headers_a)
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("retry-after", blocked.headers)
            self.assertEqual(blocked.headers.get("x-ratelimit-remaining"), "0")

            # Other IP still succeeds, and internal UI /models is unaffected
            self.assertEqual(client.get("/v1/filters", headers=headers_b).status_code, 200)
            self.assertEqual(client.get("/models", headers=headers_a).status_code, 200)


if __name__ == "__main__":
    unittest.main()
