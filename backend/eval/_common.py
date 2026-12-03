"""Shared helpers for the evaluation harness (paths, dataset loading)."""

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
# Make `app.*` importable when running scripts as `uv run python eval/xxx.py`
sys.path.insert(0, str(BACKEND_ROOT))

EVAL_DIR = Path(__file__).resolve().parent
DATASET_PATH = EVAL_DIR / "golden_dataset.json"
RESULTS_DIR = EVAL_DIR / "results"

MODES = ("dense", "sparse", "hybrid")


def load_dataset() -> list[dict]:
    with open(DATASET_PATH, encoding="utf-8") as f:
        return json.load(f)


def norm_title(title: str | None) -> str:
    return (title or "").strip().lower()


def titles_from_results(results: list[dict]) -> list[str]:
    """Ordered, de-duplicated titles of retrieved chunks (best-ranked first)."""
    seen: set[str] = set()
    ordered: list[str] = []
    for r in results:
        t = norm_title(r.get("title"))
        if t and t not in seen:
            seen.add(t)
            ordered.append(t)
    return ordered


def ensure_results_dir() -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    return RESULTS_DIR
