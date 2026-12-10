import unittest

from llm_rankings.combined_models import CombinedModel
from llm_rankings.database import CatalogSnapshot
from llm_rankings.or_models import InputModality, OutputModality
from llm_rankings.provider_endpoints import ModelProviderEndpoint
from llm_rankings.query import (
    ModelQuery,
    compare_models,
    compute_usage_cost,
    creator_label,
    get_filter_facets,
    get_model_detail,
    get_model_providers,
    parse_sort_spec,
    parse_timestamp_ms,
    passes_name_query,
    search_models,
)


def _make_snapshot() -> CatalogSnapshot:
    models = (
        CombinedModel(
            id="openai/gpt-5",
            name="OpenAI: GPT-5",
            creator="openai",
            description="Flagship OpenAI model",
            created=1754006400000.0,  # 2025-08-01T00:00:00Z
            knowledge_cutoff=1746057600000.0,  # 2025-05-01T00:00:00Z
            context_length=400_000,
            url_openrouter="https://openrouter.ai/openai/gpt-5",
            url_artificial_analysis="https://artificialanalysis.ai/models/gpt-5",
            input_modalities=[InputModality.TEXT, InputModality.IMAGE],
            output_modalities=[OutputModality.TEXT],
            pricing_input=1.25,
            pricing_output=10.0,
            selected_provider="OpenAI",
            throughput=110.0,
            latency_ms=850.0,
            benchmark_or_intelligence_index=68.5,
            benchmark_coding=61.2,
            benchmark_coding_frontier=58.0,
            benchmark_coding_terminal=66.0,
            is_open_weights=False,
            parameters_b=None,
        ),
        CombinedModel(
            id="anthropic/claude-4.1-opus",
            name="Anthropic: Claude 4.1 Opus",
            creator="anthropic",
            description="High intelligence model",
            created=1759276800000.0,  # 2025-10-01T00:00:00Z
            knowledge_cutoff=1751328000000.0,  # 2025-07-01T00:00:00Z
            context_length=200_000,
            url_openrouter="https://openrouter.ai/anthropic/claude-4.1-opus",
            input_modalities=[InputModality.TEXT, InputModality.IMAGE, InputModality.FILE],
            output_modalities=[OutputModality.TEXT],
            pricing_input=15.0,
            pricing_output=75.0,
            selected_provider="Anthropic",
            throughput=70.0,
            latency_ms=1200.0,
            benchmark_or_intelligence_index=72.0,
            benchmark_coding=65.4,
            benchmark_coding_frontier=62.0,
            benchmark_coding_terminal=70.5,
            is_open_weights=False,
            parameters_b=None,
        ),
        CombinedModel(
            id="meta-llama/llama-4-70b",
            name="Meta: Llama 4 70B",
            creator="meta-llama",
            description="Open weights model",
            created=1743465600000.0,  # 2025-04-01T00:00:00Z
            knowledge_cutoff=1735689600000.0,  # 2025-01-01T00:00:00Z
            context_length=128_000,
            url_openrouter="https://openrouter.ai/meta-llama/llama-4-70b",
            input_modalities=[InputModality.TEXT],
            output_modalities=[OutputModality.TEXT],
            pricing_input=0.2,
            pricing_output=0.6,
            selected_provider="DeepInfra",
            throughput=210.0,
            latency_ms=320.0,
            benchmark_or_intelligence_index=51.0,
            benchmark_coding=44.0,
            is_open_weights=True,
            parameters_b=70.0,
        ),
        CombinedModel(
            id="rekaai/reka-flash",
            name="Reka Flash",
            creator="rekaai",
            created=None,
            knowledge_cutoff=None,
            context_length=128_000,
            input_modalities=[InputModality.TEXT, InputModality.AUDIO],
            output_modalities=[OutputModality.TEXT, OutputModality.AUDIO],
            pricing_input=None,
            pricing_output=None,
            selected_provider=None,
            throughput=None,
            latency_ms=None,
            benchmark_or_intelligence_index=None,
            benchmark_coding=None,
            is_open_weights=None,
            parameters_b=None,
        ),
    )
    endpoints = {
        "meta-llama/llama-4-70b": (
            ModelProviderEndpoint(
                id="meta-llama/llama-4-70b|together",
                model_id="meta-llama/llama-4-70b",
                provider_name="Together",
                tag="together",
                name="Together | Llama 4 70B",
                pricing_input=0.5,
                pricing_output=1.0,
                throughput_p50=180.0,
                latency_p50=400.0,
                uptime_last_30m=99.8,
                quantization="fp8",
            ),
            ModelProviderEndpoint(
                id="meta-llama/llama-4-70b|deepinfra",
                model_id="meta-llama/llama-4-70b",
                provider_name="DeepInfra",
                tag="deepinfra",
                name="DeepInfra | Llama 4 70B",
                pricing_input=0.2,
                pricing_output=0.6,
                throughput_p50=210.0,
                latency_p50=320.0,
                uptime_last_30m=99.9,
                quantization="bf16",
            ),
        ),
    }
    return CatalogSnapshot(
        models=models,
        models_by_id={m.id: m for m in models},
        endpoints_by_model_id=endpoints,
        total_provider_endpoints=2,
    )


class QueryHelperTests(unittest.TestCase):
    def test_creator_label_parity(self):
        self.assertEqual(creator_label("openai", "OpenAI: GPT-5"), "OpenAI")
        self.assertEqual(creator_label("rekaai", "Reka Flash"), "Reka")
        self.assertEqual(creator_label("meta-llama", "Llama 4"), "Meta Llama")
        self.assertEqual(creator_label(None, "Something"), "")

    def test_name_query_rules(self):
        self.assertTrue(
            passes_name_query(
                "Anthropic: Claude 4.1 Opus", "anthropic/claude-4.1-opus", "4.1", True
            )
        )
        self.assertFalse(
            passes_name_query("Anthropic: Claude 4.1 Opus", "anthropic/claude-4.1-opus", "4", True)
        )
        self.assertTrue(passes_name_query("OpenAI: GPT-5", "openai/gpt-5", "gpt 5", True))
        self.assertTrue(passes_name_query("OpenAI: GPT-5", "openai/gpt-5", "claude, gpt 5", True))
        self.assertFalse(passes_name_query("OpenAI: GPT-5", "openai/gpt-5", "gpt, -5", True))
        self.assertFalse(passes_name_query(None, None, "gpt", False))
        self.assertTrue(passes_name_query(None, None, "gpt", True))

    def test_timestamp_parsing(self):
        start = parse_timestamp_ms("2025-10-01", end_of_day_for_date_only=False)
        end = parse_timestamp_ms("2025-10-01", end_of_day_for_date_only=True)
        self.assertEqual(start, 1759276800000.0)
        assert start is not None and end is not None
        self.assertGreater(end, start)
        self.assertEqual(parse_timestamp_ms("1759276800000"), 1759276800000.0)
        self.assertEqual(parse_timestamp_ms("2025-10-01T00:00:00Z"), 1759276800000.0)
        with self.assertRaises(ValueError):
            parse_timestamp_ms("not-a-date")

    def test_usage_cost(self):
        # 10M * (0.9 * 1.25 + 0.1 * 10.0) = 10 * 2.125 = 21.25
        self.assertAlmostEqual(compute_usage_cost(10.0, 1.25, 10.0) or 0.0, 21.25)
        self.assertIsNone(compute_usage_cost(None, 1.25, 10.0))
        self.assertIsNone(compute_usage_cost(10.0, None, 10.0))

    def test_sort_spec_validation(self):
        self.assertEqual(parse_sort_spec(None)[0].field, "intelligence")
        self.assertEqual(parse_sort_spec("none"), [])
        parsed = parse_sort_spec("pricing_input:asc,coding:desc")
        self.assertEqual(
            [(s.field, s.direction) for s in parsed], [("pricing_input", "asc"), ("coding", "desc")]
        )
        with self.assertRaises(ValueError):
            parse_sort_spec("bogus:desc")
        with self.assertRaises(ValueError):
            parse_sort_spec("intelligence:sideways")


class QueryEngineTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = _make_snapshot()

    def test_default_sort_and_ranking(self):
        res = search_models(self.snapshot, ModelQuery())
        self.assertEqual(res.total, 4)
        self.assertEqual(
            [m.id for m in res.items],
            [
                "anthropic/claude-4.1-opus",
                "openai/gpt-5",
                "meta-llama/llama-4-70b",
                "rekaai/reka-flash",
            ],
        )
        self.assertEqual([m.rank for m in res.items], [1, 2, 3, 4])

    def test_nulls_always_sort_last_on_asc(self):
        res = search_models(self.snapshot, ModelQuery(sort="pricing_input:asc"))
        self.assertEqual(
            [m.id for m in res.items],
            [
                "meta-llama/llama-4-70b",
                "openai/gpt-5",
                "anthropic/claude-4.1-opus",
                "rekaai/reka-flash",
            ],
        )

    def test_unsorted_omits_rank(self):
        res = search_models(self.snapshot, ModelQuery(sort="none"))
        self.assertEqual(res.sort, "none")
        self.assertTrue(all(item.rank is None for item in res.items))

    def test_filters_and_include_missing(self):
        # Creator matches both label and raw slug
        res = search_models(self.snapshot, ModelQuery(creators=["meta-llama", "Reka"]))
        self.assertEqual({m.id for m in res.items}, {"meta-llama/llama-4-70b", "rekaai/reka-flash"})

        # Open weights filter with include_missing=False drops unknown
        res_open = search_models(
            self.snapshot, ModelQuery(open_weights=True, include_missing=False)
        )
        self.assertEqual([m.id for m in res_open.items], ["meta-llama/llama-4-70b"])

        # Open weights filter with include_missing=True keeps unknown
        res_open_inc = search_models(
            self.snapshot, ModelQuery(open_weights=True, include_missing=True)
        )
        self.assertEqual(
            {m.id for m in res_open_inc.items}, {"meta-llama/llama-4-70b", "rekaai/reka-flash"}
        )

        # Modalities all-of
        res_mod = search_models(
            self.snapshot,
            ModelQuery(input_modalities=[InputModality.TEXT, InputModality.FILE]),
        )
        self.assertEqual([m.id for m in res_mod.items], ["anthropic/claude-4.1-opus"])

        # Date range
        res_date = search_models(
            self.snapshot,
            ModelQuery(
                created_after="2025-07-01", created_before="2025-10-01", include_missing=False
            ),
        )
        self.assertEqual(
            {m.id for m in res_date.items}, {"openai/gpt-5", "anthropic/claude-4.1-opus"}
        )

    def test_usage_cost_filter_and_sort(self):
        with self.assertRaises(ValueError):
            ModelQuery(usage_cost_max=5.0)
        with self.assertRaises(ValueError):
            ModelQuery(sort="usage_cost:asc")

        res = search_models(
            self.snapshot,
            ModelQuery(
                tokens_millions=10.0,
                usage_cost_max=25.0,
                include_missing=False,
                sort="usage_cost:asc",
            ),
        )
        self.assertEqual([m.id for m in res.items], ["meta-llama/llama-4-70b", "openai/gpt-5"])
        self.assertAlmostEqual(res.items[0].usage_cost or 0.0, 2.4)
        self.assertAlmostEqual(res.items[1].usage_cost or 0.0, 21.25)

    def test_pagination_ranks_across_pages(self):
        res = search_models(self.snapshot, ModelQuery(limit=2, offset=1))
        self.assertEqual(res.total, 4)
        self.assertTrue(res.has_more)
        self.assertEqual([m.rank for m in res.items], [2, 3])
        self.assertEqual([m.id for m in res.items], ["openai/gpt-5", "meta-llama/llama-4-70b"])

    def test_detail_providers_compare_and_facets(self):
        detail = get_model_detail(self.snapshot, "meta-llama/llama-4-70b", tokens_millions=5.0)
        assert detail is not None
        self.assertEqual(len(detail.providers), 2)
        self.assertEqual(detail.providers[0].provider_name, "DeepInfra")
        self.assertTrue(detail.providers[0].is_selected)
        self.assertFalse(detail.providers[1].is_selected)

        providers = get_model_providers(self.snapshot, "meta-llama/llama-4-70b")
        assert providers is not None
        self.assertEqual(providers.total, 2)
        self.assertIsNone(get_model_providers(self.snapshot, "missing/model"))

        compared = compare_models(
            self.snapshot,
            ["openai/gpt-5", "missing/id", "meta-llama/llama-4-70b", "openai/gpt-5"],
            tokens_millions=10.0,
            include_providers=True,
        )
        self.assertEqual(
            compared.requested_ids, ["openai/gpt-5", "missing/id", "meta-llama/llama-4-70b"]
        )
        self.assertEqual(compared.not_found_ids, ["missing/id"])
        self.assertEqual(
            [m.id for m in compared.models], ["openai/gpt-5", "meta-llama/llama-4-70b"]
        )
        self.assertEqual(len(compared.models[1].providers or []), 2)

        facets = get_filter_facets(self.snapshot)
        self.assertEqual(facets.total_models, 4)
        self.assertEqual(
            [c.label for c in facets.creators], ["Anthropic", "Meta", "OpenAI", "Reka"]
        )
        assert facets.ranges.intelligence is not None
        self.assertEqual(facets.ranges.intelligence.min, 51.0)
        self.assertEqual(facets.ranges.intelligence.max, 72.0)


if __name__ == "__main__":
    unittest.main()
