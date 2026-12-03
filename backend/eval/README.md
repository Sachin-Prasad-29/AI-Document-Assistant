# RAG Evaluation Pipeline (DeepEval)

Evaluates the three layers of the RAG flow and compares **dense vs sparse (BM25) vs hybrid (RRF)** retrieval, so the result can be cited in a resume:

1. **Retriever** — `eval/run_retrieval_eval.py`: pure IR metrics (Hit@k, Recall@k, Precision@k, MRR, NDCG@k). Free, no LLM calls.
2. **Generator** — `eval/run_deepeval_eval.py --stage generator`: Faithfulness, Answer Relevancy, GEval Correctness of answers produced from retrieved context.
3. **Pipeline** — `eval/run_deepeval_eval.py --stage pipeline`: end-to-end, all metrics. Also `--stage retriever` for Contextual Precision/Recall/Relevancy judged by the LLM.

Everything runs against the **real** retrieval path (`app.services.vector_store.search`) and the **real** app LLM (`settings.llm_model`), so numbers reflect the shipped system.

## 1. Upload the golden documents

Upload every file in `eval/golden_docs/` (10 docs: Acme Corp leave, WFH, travel, IT security, onboarding, performance, data retention, expenses, health insurance, incident response).

> File names matter: the upload endpoint sets the document title to the **filename stem** (e.g. `Leave-Policy.md` → title `Leave-Policy`), and the golden dataset expects those exact titles. Do not rename files before uploading.

Via the frontend: Documents → Upload → pick all 10 files.
Via the API (example, replace `$TOKEN`):

```bash
for f in eval/golden_docs/*.md; do
  curl -X POST http://localhost:8000/documents/upload \
    -H "Authorization: Bearer $TOKEN" -F "file=@$f"
done
```

Check `GET /documents` until all 10 show `"status": "ready"`.

## 2. Retriever eval (fast, offline metrics)

```bash
cd backend
uv run python eval/run_retrieval_eval.py                # grid: dense/sparse/hybrid × k in {1,4,8}
uv run python eval/run_retrieval_eval.py --ks 4 --modes hybrid
```

Writes `eval/results/retrieval_<mode>_k<k>.json`, `retrieval_summary.json`. The summary also breaks results down by question type and by retrieval hint (keyword vs semantic), which is what dense-vs-sparse hinges on.

## 3. DeepEval eval (LLM-judged — spends API calls)

```bash
uv run python eval/run_deepeval_eval.py --stage retriever --modes all --k 4     # context quality only
uv run python eval/run_deepeval_eval.py --stage generator --modes all --k 4      # answer quality given context
uv run python eval/run_deepeval_eval.py --stage pipeline  --modes all --k 4      # end-to-end, all metrics
```

- Judge: `GeminiModel(model=settings.llm_model)` by default; override with `--judge` / `--gen-model`.
- Cost warning: 57 questions × 3 modes × up to 6 metrics ≈ several hundred LLM calls. Use `--limit 10` for a smoke run.
- Writes `eval/results/deepeval_<stage>_<mode>_k<k>.json` and updates `deepeval_summary.json`.
- Out-of-scope questions (q56, q57) are included on purpose: a grounded model should refuse, and Faithfulness/Correctness score that refusal.

## 4. Report

```bash
uv run python eval/gen_report.py   # -> eval/results/REPORT.md + summary.csv
```

`REPORT.md` contains the dense/sparse/hybrid comparison tables, per-hint and per-type breakdowns, auto-computed hybrid-vs-dense deltas, and resume-ready takeaways. `summary.csv` feeds any chart tool.

## Golden dataset

`eval/golden_dataset.json` — 57 questions:

| Type | Count | Purpose |
|---|---|---|
| single-doc | 51 | facts from one document |
| multi-doc | 4 | requires chunks from 2 documents (tests Recall@k) |
| out-of-scope | 2 | not in the KB; model must refuse (tests faithfulness) |

`retrieval_hint` tags each question as `keyword` (exact terms/numbers → BM25-friendly),
`semantic` (paraphrased → dense-friendly), or `mixed`. This is the lever behind the
hybrid-vs-dense story: keyword questions favour sparse, paraphrases favour dense, RRF fusion gets both.

## Notes & caveats

- Evaluation searches the **whole collection** (no user filter) — the eval DB should contain only the golden docs.
- First run downloads the BM25 model (`Qdrant/bm25`, ~100 MB) via fastembed.
- Documents uploaded through the app keep uploader metadata, but retrieval eval ignores it.
- Qdrant must be running at `QDRANT_URL` (default `http://localhost:6333`).
- deepeval telemetry is opted out inside the scripts (`DEEPEVAL_TELEMETRY_OPT_OUT=YES`).
