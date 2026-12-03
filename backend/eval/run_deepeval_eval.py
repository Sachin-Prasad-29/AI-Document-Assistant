"""Stage 2 — DeepEval-judged evaluation of retriever, generator and pipeline.

Steps mirror the RAG flow:
  retriever -> measure Contextual Precision / Recall / Relevancy of the chunks
               (judged against expected_answer)
  generator -> run the actual app LLM over retrieved context and measure
               Faithfulness, Answer Relevancy and GEval Correctness
  pipeline  -> end-to-end: retrieval + generation, all six metrics

The judge LLM is Gemini via deepeval.models.GeminiModel (same provider the
backend already uses). Override with --judge.

Usage (from backend/):
    uv run python eval/run_deepeval_eval.py --stage all --modes all --k 4
    uv run python eval/run_deepeval_eval.py --stage retriever --modes hybrid --k 4 --limit 20

NOTE: this makes many LLM calls (roughly cases x metrics x 2-4 calls).
Use --limit for smoke tests. Set --stage retriever to skip generation entirely.
"""

import argparse
import json
import sys
import traceback
from pathlib import Path
from langchain_openrouter import ChatOpenRouter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import os
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")

from _common import load_dataset, titles_from_results, ensure_results_dir, MODES

from app.config import settings
from app.services import vector_store

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualPrecisionMetric,
    ContextualRecallMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
    GEval,
)
from deepeval.models import GeminiModel
from deepeval.test_case import LLMTestCase, SingleTurnParams
from langchain_google_genai import ChatGoogleGenerativeAI


RAG_SYSTEM = (
    "You are a helpful assistant for Acme Corp employees. Answer the question using "
    "ONLY the provided context passages. If the answer is not contained in the context, "
    "reply exactly with: 'This information is not available in the knowledge base.' "
    "Be concise."
)


def _content_to_text(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


def generate_answer(question: str, contexts: list[str], model_name: str) -> str:
    llm = ChatOpenRouter(
        model="google/gemma-4-26b-a4b-it:free",
    )
    context_text = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(contexts))
    resp = llm.invoke(
        [("system", RAG_SYSTEM), ("human", f"Context:\n{context_text}\n\nQuestion: {question}")]
    )
    return _content_to_text(resp.content)


def build_metrics(stage: str, judge) -> dict:
    """Fresh metric instances per case so scores/reasons never leak between cases."""
    m = {}

    def contextual_precision():
        return ContextualPrecisionMetric(threshold=0.5, model=judge, async_mode=False)

    def contextual_recall():
        return ContextualRecallMetric(threshold=0.5, model=judge, async_mode=False)

    def contextual_relevancy():
        return ContextualRelevancyMetric(threshold=0.5, model=judge, async_mode=False)

    def faithfulness():
        return FaithfulnessMetric(threshold=0.5, model=judge, async_mode=False)

    def answer_relevancy():
        return AnswerRelevancyMetric(threshold=0.5, model=judge, async_mode=False)

    def correctness():
        return GEval(
            name="Correctness",
            criteria=(
                "Determine whether the ACTUAL OUTPUT is factually consistent with the "
                "EXPECTED OUTPUT. A refusal to answer is correct ONLY when the expected "
                "output says the information is unavailable. Penalize contradictions and "
                "invented facts; ignore wording differences."
            ),
            evaluation_params=[
                SingleTurnParams.INPUT,
                SingleTurnParams.ACTUAL_OUTPUT,
                SingleTurnParams.EXPECTED_OUTPUT,
            ],
            model=judge,
            threshold=0.5,
            async_mode=False,
        )

    if stage in ("retriever", "pipeline"):
        m["contextual_precision"] = contextual_precision
        m["contextual_recall"] = contextual_recall
        m["contextual_relevancy"] = contextual_relevancy
    if stage in ("generator", "pipeline"):
        m["faithfulness"] = faithfulness
        m["answer_relevancy"] = answer_relevancy
        m["correctness"] = correctness
    return m


def measure(metric, test_case) -> dict:
    try:
        metric.measure(test_case)
        score = getattr(metric, "score", None)
        threshold = getattr(metric, "threshold", 0.5) or 0.5
        return {
            "score": round(score, 4) if score is not None else None,
            "reason": getattr(metric, "reason", None),
            "passed": (score is not None and score >= threshold),
        }
    except Exception as e:
        print(f"      ! metric error: {e}")
        return {"score": None, "reason": None, "passed": None, "error": f"{e}\n{traceback.format_exc()}"}


def summarize(cases: list[dict], metric_names: list[str]) -> dict:
    summary = {"n_cases": len(cases)}
    for name in metric_names:
        vals = [c["metrics"][name]["score"] for c in cases if name in c["metrics"]]
        vals = [v for v in vals if v is not None]
        passed = [c["metrics"][name]["passed"] for c in cases if name in c["metrics"]]
        passed = [p for p in passed if p is not None]
        summary[name] = {
            "mean": round(sum(vals) / len(vals), 4) if vals else None,
            "pass_rate": round(sum(1 for p in passed if p) / len(passed), 4) if passed else None,
            "n_scored": len(vals),
        }
    return summary


def run_config(stage: str, mode: str, k: int, judge, dataset: list[dict], gen_model: str) -> dict:
    need_gen = stage in ("generator", "pipeline")
    metric_factories = build_metrics(stage, judge)
    metric_names = list(metric_factories)

    print(f"\n=== stage={stage} mode={mode} k={k} ({len(dataset)} cases) ===")
    cases = []
    for i, item in enumerate(dataset, 1):
        print(f"  [{i}/{len(dataset)}] {item['id']}  {item['question'][:80]}")
        retrieved = vector_store.search(item["question"], k=k, mode=mode)
        ranked = titles_from_results(retrieved)
        contexts = [r["text"] for r in retrieved] or ["(no passages retrieved)"]

        if need_gen:
            try:
                answer = generate_answer(item["question"], contexts, gen_model)
            except Exception as e:
                print(f"      ! generation failed: {e}")
                answer = "(generation failed)"
        else:
            answer = item["expected_answer"]

        test_case = LLMTestCase(
            input=item["question"],
            actual_output=answer,
            expected_output=item["expected_answer"],
            retrieval_context=contexts,
        )

        case_metrics = {}
        for name, factory in metric_factories.items():
            case_metrics[name] = measure(factory(), test_case)
            s = case_metrics[name]["score"]
            print(f"      {name}: {s if s is None else f'{s:.3f}'}")

        cases.append(
            {
                "id": item["id"],
                "question": item["question"],
                "expected_documents": item["expected_documents"],
                "retrieved_titles": ranked,
                "answer": answer,
                "metrics": case_metrics,
            }
        )

    return {
        "stage": stage,
        "mode": mode,
        "k": k,
        "n_cases": len(cases),
        "summary": summarize(cases, metric_names),
        "cases": cases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", choices=["retriever", "generator", "pipeline", "all"], default="all")
    parser.add_argument("--modes", nargs="+", default=list(MODES), choices=[*MODES, "all"])
    parser.add_argument("--k", type=int, default=settings.retrieval_k)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--judge", default=settings.llm_model, help="deepeval judge model")
    parser.add_argument("--gen-model", default=settings.llm_model, help="model used to generate answers")
    args = parser.parse_args()

    modes = list(MODES) if "all" in args.modes else args.modes
    stages = ["retriever", "generator", "pipeline"] if args.stage == "all" else [args.stage]

    dataset = load_dataset()
    if args.limit:
        dataset = dataset[: args.limit]

    print(f"judge={args.judge}  gen_model={args.gen_model}  k={args.k}  modes={modes}  stages={stages}")
    judge = GeminiModel(model=args.judge, api_key=settings.google_api_key)

    results_dir = ensure_results_dir()
    summary_path = results_dir / "deepeval_summary.json"
    summary = {}
    if summary_path.exists():
        with open(summary_path, encoding="utf-8") as f:
            summary = json.load(f)

    for stage in stages:
        for mode in modes:
            result = run_config(stage, mode, args.k, judge, dataset, args.gen_model)
            out_path = results_dir / f"deepeval_{stage}_{mode}_k{args.k}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            summary[f"{stage}:{mode}@k{args.k}"] = result["summary"]
            print(f"  -> saved {out_path}")

    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"\nSaved summary -> {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
