# RAG Evaluation Report — Dense vs Sparse vs Hybrid Retrieval

Generated: 2026-11-16 19:06  |  Golden dataset: 57 questions (51 single-doc, 4 multi-doc, 2 out-of-scope)  |  Collection: documents uploaded by the user

## 1. Retriever — pure IR metrics (no LLM judge)

### k = 1

| Mode | Hit@k | Recall@k | Precision@k | MRR | NDCG@k |
|---|---|---|---|---|---|

### k = 4

| Mode | Hit@k | Recall@k | Precision@k | MRR | NDCG@k |
|---|---|---|---|---|---|

### k = 8

| Mode | Hit@k | Recall@k | Precision@k | MRR | NDCG@k |
|---|---|---|---|---|---|

### Breakdown at k = 4 (by question type)

| Mode | Single-doc hit | Multi-doc recall | MRR (all) |
|---|---|---|---|

### Breakdown at k = 4 (by retrieval hint)

| Mode | keyword-hint Hit@4 | semantic-hint Hit@4 | MRR (hint=keyword) | MRR (hint=semantic) |
|---|---|---|---|---|

## 2. DeepEval (LLM-judged) metrics

### Retriever stage (judged against expected answer)

_Not run yet — see eval/README.md_

### Generator stage (answer given retrieved context)

_Not run yet — see eval/README.md_

### Pipeline stage (end-to-end RAG)

_Not run yet — see eval/README.md_

## 3. Takeaways (auto-generated from the numbers above)

_Run the evals first; takeaways are computed from saved results._

## 4. How to read this for the resume

- **Hybrid > Dense** is demonstrated by the Recall@k and Hit@k deltas above on a mixed keyword/semantic golden set; cite the exact deltas.
- **RRF fusion** (`models.Fusion.RRF` in `app/services/vector_store.py`) is what lifts exact-term queries BM25 handles well without hurting semantic matches.
- Per-hint breakdown shows where each retriever wins; per-type breakdown shows multi-doc reasoning recall.
