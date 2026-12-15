import os
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from llm_rankings.combined_models import CombinedModel
from llm_rankings.or_models import InputModality, OutputModality
from llm_rankings.progress_index import (
    PROGRESS_VERSION,
    apply_progress_index,
    parse_progress_page,
    progress_by_openrouter_id,
    read_progress_benchmark_error,
)

_PAGE = """
<title>Progress Index v1</title>
{"progressIndex":"Progress Index"}
<script>{"models":[
{"slug":"claude-opus-4-8","name":"Claude Opus 4.8 (Max)","releaseDate":"2026-05-28","progressIndex":317.234871890896},
{"slug":"claude-opus-5","name":"Claude Opus 5 (Max)","releaseDate":"2026-07-24","progressIndex":334.7967111487},
{"slug":"claude-3-opus","name":"Claude 3 Opus","releaseDate":"2024-03-04","progressIndex":152.76},
{"slug":"old","name":"Old","releaseDate":"2024-07-24","progressIndex":156.66},
{"slug":"new","name":"New","releaseDate":"2024-11-18","progressIndex":161.04},
{"slug":"tie-a","name":"A","releaseDate":"2025-10-21","progressIndex":225.04},
{"slug":"tie-b","name":"B","releaseDate":"2025-10-21","progressIndex":199.94},
{"slug":"ignored-heuristic","name":"Ignored","releaseDate":"2026-01-01","progressIndex":1.04}
]}</script>
"""

_PAYLOAD = {
    "data": [
        {
            "aa_slug": "claude-opus-4-8",
            "openrouter_slug": "anthropic/claude-opus-4.8",
            "heuristic_openrouter_slug": None,
        },
        {
            "aa_slug": "ignored-heuristic",
            "openrouter_slug": None,
            "heuristic_openrouter_slug": "anthropic/claude-opus-4.8",
        },
        {"aa_slug": "claude-opus-5", "openrouter_slug": "anthropic/claude-opus-5"},
        {
            "aa_slug": "claude-3-opus",
            "openrouter_slug": None,
            "heuristic_openrouter_slug": "anthropic/claude-3-opus",
        },
        {"aa_slug": "old", "openrouter_slug": "mistralai/mistral-large-2407"},
        {"aa_slug": "new", "openrouter_slug": "mistralai/mistral-large-2407"},
        {"aa_slug": "tie-a", "openrouter_slug": "qwen/qwen3-vl-32b-instruct"},
        {"aa_slug": "tie-b", "openrouter_slug": "qwen/qwen3-vl-32b-instruct"},
    ]
}


def _model(model_id: str, url: str | None = None) -> CombinedModel:
    return CombinedModel(
        id=model_id,
        name=model_id,
        input_modalities=[InputModality.TEXT],
        output_modalities=[OutputModality.TEXT],
        url_artificial_analysis=url,
    )


class ParseTests(unittest.TestCase):
    def test_rounds_scores_from_escaped_page(self):
        html = _PAGE.replace('"', '\\"')
        scores = parse_progress_page(html)
        self.assertEqual(scores["claude-opus-4-8"].score, 317.2)
        self.assertEqual(scores["claude-opus-5"].score, 334.8)
        self.assertEqual(scores["claude-3-opus"].score, 152.8)
        self.assertEqual(scores["old"].release_date, "2024-07-24")

    def test_rejects_a_page_that_is_not_v1(self):
        with self.assertRaises(ValueError):
            parse_progress_page('{"models":[{"slug":"a","releaseDate":"2026-01-01","progressIndex":1}]}')


class JoinTests(unittest.TestCase):
    def test_explicit_beats_heuristic_and_ties_stay_empty(self):
        chosen = progress_by_openrouter_id(_PAYLOAD, parse_progress_page(_PAGE))
        self.assertEqual(chosen["anthropic/claude-opus-4.8"].score, 317.2)
        self.assertEqual(chosen["anthropic/claude-opus-4.8"].slug, "claude-opus-4-8")
        self.assertEqual(chosen["anthropic/claude-3-opus"].score, 152.8)
        self.assertEqual(chosen["mistralai/mistral-large-2407"].slug, "new")
        self.assertEqual(chosen["mistralai/mistral-large-2407"].score, 161.0)
        self.assertNotIn("qwen/qwen3-vl-32b-instruct", chosen)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = Path("/tmp") / f"progress-index-{uuid4().hex}"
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

    def _write_live(self, model_id: str, score: float) -> None:
        connection = sqlite3.connect(self.data_dir / "database.db")
        connection.execute("CREATE TABLE models (id TEXT, benchmark_progress REAL)")
        connection.execute("INSERT INTO models VALUES (?, ?)", (model_id, score))
        connection.commit()
        connection.close()

    def test_success_assigns_scores_and_fills_a_missing_page(self):
        models = [
            _model("anthropic/claude-opus-4.8"),
            _model("anthropic/claude-opus-5", "https://artificialanalysis.ai/models/kept"),
            _model("anthropic/claude-3-opus"),
            _model("mistralai/mistral-large-2407"),
            _model("qwen/qwen3-vl-32b-instruct"),
            _model("unknown"),
        ]
        with (
            patch("llm_rankings.progress_index._get_text", return_value=_PAGE),
            patch("llm_rankings.progress_index._get_json") as get_json,
        ):
            apply_progress_index(models, _PAYLOAD)
        get_json.assert_not_called()
        self.assertEqual(models[0].benchmark_progress, 317.2)
        self.assertEqual(
            models[0].url_artificial_analysis,
            "https://artificialanalysis.ai/models/claude-opus-4-8",
        )
        self.assertEqual(models[1].benchmark_progress, 334.8)
        self.assertEqual(models[1].url_artificial_analysis, "https://artificialanalysis.ai/models/kept")
        self.assertEqual(models[2].benchmark_progress, 152.8)
        self.assertEqual(models[3].benchmark_progress, 161.0)
        self.assertIsNone(models[4].benchmark_progress)
        self.assertIsNone(models[5].benchmark_progress)
        self.assertIsNone(read_progress_benchmark_error())
        version = (self.data_dir / "cache" / "openrouter" / "progress_index_version.json").read_text()
        self.assertIn(PROGRESS_VERSION, version)

    def test_failure_keeps_the_stored_score(self):
        self._write_live("anthropic/claude-opus-4.8", 317.2)
        models = [_model("anthropic/claude-opus-4.8", "https://artificialanalysis.ai/models/kept")]
        with patch("llm_rankings.progress_index._get_text", side_effect=ValueError("down")):
            apply_progress_index(models, _PAYLOAD)
        self.assertEqual(models[0].benchmark_progress, 317.2)
        self.assertEqual(models[0].url_artificial_analysis, "https://artificialanalysis.ai/models/kept")
        self.assertEqual(read_progress_benchmark_error(), "Progress Index fetch failed.")

    def test_missing_version_keeps_the_stored_score(self):
        self._write_live("anthropic/claude-opus-4.8", 300.0)
        models = [_model("anthropic/claude-opus-4.8")]
        with patch("llm_rankings.progress_index._get_text", return_value="<html>no index</html>"):
            apply_progress_index(models, _PAYLOAD)
        self.assertEqual(models[0].benchmark_progress, 300.0)
        self.assertEqual(read_progress_benchmark_error(), "Progress Index fetch failed.")
