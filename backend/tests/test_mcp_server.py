import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_query import _make_snapshot

from llm_rankings.api import create_app

_MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _parse_mcp_response(response) -> dict:
    content_type = response.headers.get("content-type", "")
    if "application/json" in content_type:
        return response.json()
    for line in response.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[len("data: ") :])
    raise AssertionError(f"Unable to parse MCP response ({content_type}): {response.text!r}")


class McpServerDisabledTests(unittest.TestCase):
    def test_mcp_disabled_by_default(self):
        app = create_app(enable_public_api=False, enable_mcp=False, run_background_tasks=False)
        with TestClient(app) as client:
            resp = client.post(
                "/mcp",
                headers=_MCP_HEADERS,
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                follow_redirects=False,
            )
            self.assertEqual(resp.status_code, 404)


class McpServerEnabledTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = _make_snapshot()

    def _rpc(
        self,
        client: TestClient,
        method: str,
        params: dict | None = None,
        *,
        req_id: int = 1,
        headers=None,
    ):
        req_headers = {**_MCP_HEADERS, **(headers or {})}
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        return client.post("/mcp", headers=req_headers, json=payload, follow_redirects=False)

    def test_mcp_initialize_tools_and_resources(self):
        app = create_app(
            enable_public_api=False,
            enable_mcp=True,
            mcp_rpm=60,
            run_background_tasks=False,
        )
        with (
            patch("llm_rankings.mcp_server.get_catalog_snapshot", return_value=self.snapshot),
            patch("llm_rankings.mcp_server.database_ready", return_value=True),
            patch("llm_rankings.mcp_server.is_refresh_in_progress", return_value=False),
            patch(
                "llm_rankings.mcp_server.last_refresh_at_iso",
                return_value="2026-12-09T00:00:00+00:00",
            ),
            TestClient(app) as client,
        ):
            # Must serve POST /mcp directly with no 307 trailing-slash redirect,
            # and accept plain Accept: application/json clients too.
            json_only_resp = client.post(
                "/mcp",
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                json={"jsonrpc": "2.0", "id": 99, "method": "tools/list", "params": {}},
                follow_redirects=False,
            )
            self.assertEqual(json_only_resp.status_code, 200)
            self.assertIn("application/json", json_only_resp.headers.get("content-type", ""))

            init_resp = self._rpc(
                client,
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "test-client", "version": "1.0.0"},
                },
            )
            self.assertEqual(init_resp.status_code, 200)
            self.assertIn("x-ratelimit-limit", init_resp.headers)
            init_data = _parse_mcp_response(init_resp)
            self.assertEqual(init_data["result"]["serverInfo"]["name"], "ai-model-metrics")

            # tools/list
            tools_resp = self._rpc(client, "tools/list", {}, req_id=2)
            self.assertEqual(tools_resp.status_code, 200)
            tool_names = {t["name"] for t in _parse_mcp_response(tools_resp)["result"]["tools"]}
            self.assertEqual(
                tool_names,
                {
                    "search_models",
                    "get_model",
                    "compare_models",
                    "list_filters",
                    "get_catalog_status",
                },
            )

            # tools/call: search_models
            search_resp = self._rpc(
                client,
                "tools/call",
                {
                    "name": "search_models",
                    "arguments": {
                        "open_weights": True,
                        "include_missing": False,
                        "tokens_millions": 10,
                    },
                },
                req_id=3,
            )
            self.assertEqual(search_resp.status_code, 200)
            search_result = _parse_mcp_response(search_resp)["result"]
            self.assertFalse(search_result.get("isError", False))
            structured = search_result["structuredContent"]
            self.assertEqual(structured["total"], 1)
            self.assertEqual(structured["items"][0]["id"], "meta-llama/llama-4-70b")

            # tools/call: get_model
            detail_resp = self._rpc(
                client,
                "tools/call",
                {"name": "get_model", "arguments": {"model_id": "meta-llama/llama-4-70b"}},
                req_id=4,
            )
            detail_result = _parse_mcp_response(detail_resp)["result"]
            self.assertEqual(len(detail_result["structuredContent"]["providers"]), 2)

            # tools/call: compare_models
            comp_resp = self._rpc(
                client,
                "tools/call",
                {
                    "name": "compare_models",
                    "arguments": {"model_ids": ["openai/gpt-5", "anthropic/claude-4.1-opus"]},
                },
                req_id=5,
            )
            comp_result = _parse_mcp_response(comp_resp)["result"]
            self.assertEqual(len(comp_result["structuredContent"]["models"]), 2)

            # tools/call: list_filters
            filters_resp = self._rpc(
                client,
                "tools/call",
                {"name": "list_filters", "arguments": {}},
                req_id=6,
            )
            self.assertEqual(
                _parse_mcp_response(filters_resp)["result"]["structuredContent"]["total_models"], 4
            )

            # tools/call: get_catalog_status
            status_resp = self._rpc(
                client,
                "tools/call",
                {"name": "get_catalog_status", "arguments": {}},
                req_id=7,
            )
            self.assertEqual(
                _parse_mcp_response(status_resp)["result"]["structuredContent"][
                    "total_provider_endpoints"
                ],
                2,
            )

            # resources/list & resources/read
            res_list = self._rpc(client, "resources/list", {}, req_id=8)
            uris = {r["uri"] for r in _parse_mcp_response(res_list)["result"]["resources"]}
            self.assertEqual(uris, {"catalog://meta", "catalog://filters"})

            res_read = self._rpc(client, "resources/read", {"uri": "catalog://meta"}, req_id=9)
            read_text = _parse_mcp_response(res_read)["result"]["contents"][0]["text"]
            self.assertEqual(json.loads(read_text)["total_models"], 4)

    def test_mcp_rate_limit(self):
        app = create_app(
            enable_public_api=False,
            enable_mcp=True,
            mcp_rpm=2,
            run_background_tasks=False,
        )
        with TestClient(app) as client:
            ip_headers = {"X-Forwarded-For": "198.51.100.42"}
            self.assertEqual(
                self._rpc(client, "tools/list", {}, req_id=1, headers=ip_headers).status_code, 200
            )
            self.assertEqual(
                self._rpc(client, "tools/list", {}, req_id=2, headers=ip_headers).status_code, 200
            )
            blocked = self._rpc(client, "tools/list", {}, req_id=3, headers=ip_headers)
            self.assertEqual(blocked.status_code, 429)
            self.assertIn("retry-after", blocked.headers)


if __name__ == "__main__":
    unittest.main()
