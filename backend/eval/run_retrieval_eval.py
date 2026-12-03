"""Stage 1 — Retriever evaluation with pure IR metrics (no LLM judge).

For every (search mode, k) pair in the grid, runs the golden questions through
the real retrieval path (app.services.vector_store) and computes Hit@k,
Recall@k, Precision@k, MRR and NDCG@k per question, plus aggregates by
question type and retrieval hint (keyword vs semantic).

Usage (from the backend/ directory):
    uv run python eval/run_retrieval_eval.py
    uv run python eval/run_retrieval_eval.py --modes dense sparse --ks 1 4
    uv run python eval/run_retrieval_eval.py --limit 10     # quick smoke run

Requires: the golden documents uploaded and ingested (status=ready).
Out-of-scope questions (no expected document) are skipped for these metrics.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # for `_common` imports

from _common import load_dataset, titles_from_results, ensure_results_dir, MODES
from ir_metrics import score_query

from app.services import vector_store


def aggregate(per_query: list[dict]) -> dict:
    metrics = ("hit", "recall", "precision", "mrr", "ndcg")
    out = {}
    for m in metrics:
        vals = [q[m] for q in per_query]
        out[m] = round(sum(vals) / len(vals), 4) if vals else 0.0
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modes", nargs="+", default=list(MODES), choices=MODES)
    parser.add_argument("--ks", nargs="+", type=int, default=[1, 4, 8])
    parser.add_argument("--limit", type=int, default=None, help="only use the first N dataset questions")
    args = parser.parse_args()

    dataset = load_dataset()
    scored = [d for d in dataset if d["type"] != "out-of-scope"]
    if args.limit:
        scored = scored[: args.limit]

    results_dir = ensure_results_dir()
    summary = {}

    for mode in args.modes:
        for k in args.ks:
            print(f"\n=== mode={mode}  k={k}  ({len(scored)} questions) ===")
            per_query, by_type, by_hint = [], defaultdict(list), defaultdict(list)

            for item in scored:
                # No filter: evaluate the whole collection (dedicated eval DB)
                retrieved = vector_store.search(item["question"], k=k, mode=mode)
                ranked = titles_from_results(retrieved)
                scores = score_query(item["expected_documents"], ranked, k)
                row = {
                    "id": item["id"],
                    "question": item["question"],
                    "expected_documents": item["expected_documents"],
                    "retrieved_titles": ranked,
                    **scores,
                }
                per_query.append(row)
                by_type[item["type"]].append(row)
                by_hint[item["retrieval_hint"]].append(row)
                mark = "OK " if scores["hit"] == 1.0 else "MISS"
                print(f"  {mark} {item['id']}  hit={scores['hit']:.0f} recall={scores['recall']:.2f} rr={scores['mrr']:.2f}  {item['question'][:70]}")

            config_summary = {
                "mode": mode,
                "k": k,
                "n_questions": len(per_query),
                **aggregate(per_query),
                "by_type": {t: aggregate(rows) for t, rows in sorted(by_type.items())},
                "by_hint": {h: aggregate(rows) for h, rows in sorted(by_hint.items())},
            }
            summary[f"{mode}@{k}"] = config_summary

            out_path = results_dir / f"retrieval_{mode}_k{k}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump({"summary": config_summary, "per_query": per_query}, f, indent=2, ensure_ascii=False)
            print(f"  -> aggregate: hit={config_summary['hit']} recall={config_summary['recall']} "
                  f"mrr={config_summary['mrr']} ndcg={config_summary['ndcg']}")
            print(f"  -> saved {out_path}")

    with open(results_dir / "retrieval_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nSaved summary -> {results_dir / 'retrieval_summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
