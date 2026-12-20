import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from llm_rankings.clean_data import combine_openrouter_models, openrouter_to_combined
from llm_rankings.or_models import OpenRouterAPIResponse, model_validate_noting_unknown
from llm_rankings.or_unknown import read_openrouter_unknown_attributes, record_openrouter_unknown

_ACCEPTED_INDICES = (
    "cyber_index",
    "decision_index",
    "economics_index",
    "engineering_index",
    "finance_and_accounting_index",
    "healthcare_and_medical_index",
    "legal_index",
    "multilingual_index",
    "openness_index",
    "strategy_and_ops_index",
)


def _catalog(**model_overrides) -> dict:
    model = {
        "id": "acme/widget",
        "canonical_slug": "acme/widget",
        "name": "Widget",
        "created": 1_700_000_000,
        "pricing": {"prompt": 0.000001, "completion": 0.000002},
        "context_length": 8192,
        "architecture": {
            "modality": "text->text",
            "input_modalities": ["text"],
            "output_modalities": ["text"],
        },
        "top_provider": {"is_moderated": False},
        "per_request_limits": None,
        "supported_parameters": [],
        "default_parameters": None,
        "supported_voices": None,
        "links": {"details": "/api/v1/models/acme/widget/endpoints"},
        "is_open_weight": True,
        "benchmarks": {
            "design_arena": [],
            "artificial_analysis": {
                "intelligence_index": 41.0,
                "coding_index": None,
                "agentic_index": None,
                **{name: float(index) for index, name in enumerate(_ACCEPTED_INDICES, start=1)},
            },
        },
    }
    model.update(model_overrides)
    return {"data": [model], "total_count": 1, "links": {"next": None}}


class AcceptedOpenRouterFieldsTests(unittest.TestCase):
    def test_accepted_fields_are_not_flagged(self):
        _parsed, unknown = model_validate_noting_unknown(OpenRouterAPIResponse, _catalog())
        self.assertEqual(unknown, [])

    def test_a_new_field_is_still_flagged(self):
        payload = _catalog()
        payload["data"][0]["benchmarks"]["artificial_analysis"]["brand_new_index"] = 9
        payload["data"][0]["surprise"] = True
        _parsed, unknown = model_validate_noting_unknown(OpenRouterAPIResponse, payload)
        self.assertEqual(
            unknown,
            [
                "ORArtificialAnalysisBenchmarks.brand_new_index",
                "OpenRouterModel.surprise",
            ],
        )

    def test_missing_optional_fields_still_parse(self):
        payload = _catalog()
        del payload["data"][0]["is_open_weight"]
        for name in _ACCEPTED_INDICES:
            del payload["data"][0]["benchmarks"]["artificial_analysis"][name]
        parsed, unknown = model_validate_noting_unknown(OpenRouterAPIResponse, payload)
        self.assertEqual(unknown, [])
        benchmarks = parsed.data[0].benchmarks.artificial_analysis
        self.assertIsNone(parsed.data[0].is_open_weight)
        self.assertIsNone(benchmarks.cyber_index)
        self.assertEqual(benchmarks.intelligence_index, 41.0)

    def test_combined_model_keeps_intelligence_only(self):
        parsed, _unknown = model_validate_noting_unknown(OpenRouterAPIResponse, _catalog())
        combined = openrouter_to_combined(
            parsed.data[0],
            open_weights={"acme/widget": False},
            parameters_b={},
        )
        stored = combined.model_dump()
        self.assertEqual(stored["benchmark_or_intelligence_index"], 41.0)
        self.assertIs(stored["is_open_weights"], False)
        for name in _ACCEPTED_INDICES:
            self.assertNotIn(f"benchmark_or_{name}", stored)
        self.assertNotIn("benchmark_or_coding_index", stored)
        self.assertNotIn("benchmark_or_agentic_index", stored)


class TeeVariantSkipTests(unittest.TestCase):
    def test_tee_suffix_is_detected(self):
        parsed, _unknown = model_validate_noting_unknown(
            OpenRouterAPIResponse,
            _catalog(id="acme/widget:tee", name="Widget (TEE)"),
        )
        self.assertTrue(parsed.data[0].is_tee_variant())
        base, _unknown = model_validate_noting_unknown(OpenRouterAPIResponse, _catalog())
        self.assertFalse(base.data[0].is_tee_variant())

    def test_combine_skips_tee_listings(self):
        payload = _catalog()
        tee = dict(payload["data"][0])
        tee["id"] = "acme/widget:tee"
        tee["name"] = "Widget (TEE)"
        payload["data"].append(tee)
        payload["total_count"] = 2
        parsed = OpenRouterAPIResponse.model_validate(payload)
        with (
            patch("llm_rankings.clean_data.open_weights_by_openrouter_id", return_value={}),
            patch("llm_rankings.clean_data.parameters_b_for_repo_ids", return_value={}),
            patch("llm_rankings.clean_data.apply_cached_enrichment"),
        ):
            combined = combine_openrouter_models(parsed)
        self.assertEqual([model.id for model in combined], ["acme/widget"])


class StaleUnknownFileTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = Path("/tmp") / f"or-unknown-{uuid4().hex}"
        self.data_dir.mkdir()
        self._previous = os.environ.get("DATA_DIR")
        os.environ["DATA_DIR"] = str(self.data_dir)

    def tearDown(self):
        if self._previous is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = self._previous
        for path in sorted(self.data_dir.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink()
            else:
                path.rmdir()
        self.data_dir.rmdir()

    def test_read_omits_fields_this_build_models(self):
        record_openrouter_unknown(
            "models",
            [
                "ORArtificialAnalysisBenchmarks.cyber_index",
                "OpenRouterModel.is_open_weight",
                "OpenRouterModel.surprise",
            ],
        )
        self.assertEqual(read_openrouter_unknown_attributes(), ["OpenRouterModel.surprise"])
