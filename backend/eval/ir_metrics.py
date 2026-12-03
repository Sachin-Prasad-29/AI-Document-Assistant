"""Pure information-retrieval metrics (no LLM involved).

All functions take:
  expected         – list of expected document titles (may be empty for out-of-scope)
  ranked_titles    – de-duplicated titles in retrieval order (best first)
  k                – cut-off
"""

import math

from _common import norm_title


def _ranks(ranked_titles: list[str], k: int) -> list[str]:
    # normalize defensively; callers may pass raw or pre-normalized titles
    return [norm_title(t) for t in ranked_titles[:k]]


def hit_at_k(expected: list[str], ranked_titles: list[str], k: int) -> float:
    exp = {norm_title(t) for t in expected}
    if not exp:
        return 0.0
    return 1.0 if exp.intersection(_ranks(ranked_titles, k)) else 0.0


def recall_at_k(expected: list[str], ranked_titles: list[str], k: int) -> float:
    exp = {norm_title(t) for t in expected}
    if not exp:
        return 0.0
    found = exp.intersection(_ranks(ranked_titles, k))
    return len(found) / len(exp)


def precision_at_k(expected: list[str], ranked_titles: list[str], k: int) -> float:
    exp = {norm_title(t) for t in expected}
    if not exp:
        return 0.0
    found = exp.intersection(_ranks(ranked_titles, k))
    return len(found) / k


def reciprocal_rank(expected: list[str], ranked_titles: list[str], k: int) -> float:
    exp = {norm_title(t) for t in expected}
    for i, title in enumerate(_ranks(ranked_titles, k), start=1):
        if title in exp:
            return 1.0 / i
    return 0.0


def ndcg_at_k(expected: list[str], ranked_titles: list[str], k: int) -> float:
    exp = {norm_title(t) for t in expected}
    if not exp:
        return 0.0
    dcg = sum(
        1.0 / math.log2(i + 1)
        for i, title in enumerate(_ranks(ranked_titles, k), start=1)
        if title in exp
    )
    ideal_hits = min(len(exp), k)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0


def score_query(expected: list[str], ranked_titles: list[str], k: int) -> dict:
    return {
        "hit": hit_at_k(expected, ranked_titles, k),
        "recall": recall_at_k(expected, ranked_titles, k),
        "precision": precision_at_k(expected, ranked_titles, k),
        "mrr": reciprocal_rank(expected, ranked_titles, k),
        "ndcg": ndcg_at_k(expected, ranked_titles, k),
    }
