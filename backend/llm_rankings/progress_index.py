"""Artificial Analysis Progress Index v1.

The score is one decimal. Each release contributes its best measured effort.
The page must still identify Progress Index v1; a different scale is left
stored and reported as a fetch error.

Join to the OpenRouter model id. ``openrouter_slug`` wins. A
``heuristic_openrouter_slug`` is used only when that id has no explicit row.
Several scores for one id keep the latest ``releaseDate``. Two different
slugs on that date stay empty.

The fetch runs on every rebuild. A failure keeps stored scores. A success
replaces every score, including null, and fills ``url_artificial_analysis``
only when the coding match did not set one.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from dataclasses import dataclass

from llm_rankings.coding_benchmarks import (
    _get_json,
    _get_text,
    _number,
    artificial_analysis_url,
    round_tenth,
)
from llm_rankings.combined_models import CombinedModel
from llm_rankings.util import get_cache_dir

logger = logging.getLogger(__name__)

PROGRESS_PAGE = "https://artificialanalysis.ai/evaluations/artificial-analysis-progress-index"
PROGRESS_VERSION = "1"
PROGRESS_VERSION_MARK = "Progress Index v1"
_ERROR_MESSAGE = "Progress Index fetch failed."


@dataclass(frozen=True)
class ProgressScore:
    slug: str
    release_date: str
    score: float


def parse_progress_page(html: str) -> dict[str, ProgressScore]:
    """Scores keyed by Artificial Analysis slug. One decimal, half up."""
    if PROGRESS_VERSION_MARK not in html:
        raise ValueError("Progress Index page is not v1")
    text = html.replace('\\"', '"')
    scores: dict[str, ProgressScore] = {}
    for model in _models_array(text):
        if not isinstance(model, dict):
            continue
        slug = model.get("slug")
        release_date = model.get("releaseDate")
        raw = _number(model.get("progressIndex"))
        if not isinstance(slug, str) or not slug or raw is None:
            continue
        if not isinstance(release_date, str) or not release_date:
            continue
        scores[slug] = ProgressScore(slug, release_date, float(round_tenth(raw)))
    if not scores:
        raise ValueError("Progress Index page has no scores")
    return scores


def progress_by_openrouter_id(
    payload: dict,
    scores: dict[str, ProgressScore],
) -> dict[str, ProgressScore]:
    """One Progress score per OpenRouter model id."""
    data = payload.get("data")
    if not isinstance(data, list):
        raise ValueError("Benchmark payload has no data list")
    explicit: dict[str, dict[str, ProgressScore]] = {}
    heuristic: dict[str, dict[str, ProgressScore]] = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        slug = row.get("aa_slug")
        if not isinstance(slug, str) or slug not in scores:
            continue
        score = scores[slug]
        openrouter_id = row.get("openrouter_slug")
        guessed_id = row.get("heuristic_openrouter_slug")
        if isinstance(openrouter_id, str) and openrouter_id:
            explicit.setdefault(openrouter_id, {})[slug] = score
        elif isinstance(guessed_id, str) and guessed_id:
            heuristic.setdefault(guessed_id, {})[slug] = score
    chosen: dict[str, ProgressScore] = {}
    for model_id in set(explicit) | set(heuristic):
        pool = explicit.get(model_id) or heuristic.get(model_id) or {}
        score = _choose_progress(pool)
        if score is not None:
            chosen[model_id] = score
    return chosen


def read_progress_benchmark_error() -> str | None:
    path = _error_path()
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Ignoring unreadable progress benchmark error file %s", path.as_posix())
        return None
    if not isinstance(payload, dict):
        return None
    message = payload.get("error")
    if not isinstance(message, str) or not message.strip():
        return None
    return message


def write_progress_benchmark_error(message: str | None) -> None:
    path = _error_path()
    if message is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"error": message}) + "\n", encoding="utf-8")


def apply_progress_index(models: list[CombinedModel], terminal_payload: dict | None) -> None:
    """Fill ``benchmark_progress`` before the live database is replaced."""
    stored = _read_stored_progress()
    try:
        payload = terminal_payload if terminal_payload is not None else _terminal_payload()
        scores = parse_progress_page(_get_text(PROGRESS_PAGE))
        chosen = progress_by_openrouter_id(payload, scores)
        scored = 0
        for model in models:
            score = chosen.get(model.id)
            model.benchmark_progress = None if score is None else score.score
            if model.url_artificial_analysis is None and score is not None:
                model.url_artificial_analysis = artificial_analysis_url(score.slug)
            if score is not None:
                scored += 1
        write_progress_benchmark_error(None)
        _write_version(PROGRESS_VERSION)
        logger.info("Progress Index updated (%d scored, %d models)", scored, len(models))
    except Exception:
        logger.exception("Progress Index fetch failed")
        for model in models:
            model.benchmark_progress = stored.get(model.id)
        write_progress_benchmark_error(_ERROR_MESSAGE)


def _choose_progress(pool: dict[str, ProgressScore]) -> ProgressScore | None:
    if len(pool) == 1:
        return next(iter(pool.values()))
    if not pool:
        return None
    latest = max(score.release_date for score in pool.values())
    tied = [score for score in pool.values() if score.release_date == latest]
    if len(tied) != 1:
        return None
    return tied[0]


def _models_array(text: str) -> list:
    # The page also uses progressIndex as a label. The scores are the numeric ones.
    match = re.search(r'"progressIndex"\s*:\s*-?[0-9]', text)
    if match is None:
        raise ValueError("Progress Index page has no scores")
    start = text.rfind('"models":[', 0, match.start())
    if start < 0:
        raise ValueError("Progress Index page has no models list")
    models, _ = json.JSONDecoder().raw_decode(text[start + len('"models":') :])
    if not isinstance(models, list):
        raise ValueError("Progress Index models list is not an array")
    return models


def _terminal_payload() -> dict:
    from llm_rankings.coding_benchmarks import TERMINAL_BENCH_URL

    return _get_json(TERMINAL_BENCH_URL)


def _error_path():
    return get_cache_dir() / "openrouter" / "progress_benchmark_error.json"


def _version_path():
    return get_cache_dir() / "openrouter" / "progress_index_version.json"


def _write_version(version: str) -> None:
    path = _version_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": version}) + "\n", encoding="utf-8")


def _read_stored_progress() -> dict[str, float | None]:
    from llm_rankings.database import get_database_path

    path = get_database_path()
    if not path.is_file():
        return {}
    connection = sqlite3.connect(path)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "models" not in tables:
            return {}
        columns = {row[1] for row in connection.execute("PRAGMA table_info(models)").fetchall()}
        if "benchmark_progress" not in columns:
            return {}
        stored: dict[str, float | None] = {}
        for row_id, score in connection.execute("SELECT id, benchmark_progress FROM models"):
            if isinstance(row_id, str):
                stored[row_id] = None if score is None else float(score)
        return stored
    finally:
        connection.close()
