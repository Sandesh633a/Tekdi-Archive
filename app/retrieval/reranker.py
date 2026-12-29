"""Pluggable reranker step operating on fused RRF candidates."""

from __future__ import annotations

import math
import re
from typing import List

from app.config import Settings
from app.models import RetrievedChunk
from app.retrieval.embeddings import tokenize


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


class BaseReranker:
    def rerank(self, query: str, candidates: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
        raise NotImplementedError


class HybridLocalReranker(BaseReranker):
    """Lightweight deterministic reranker combining:
    1. Exact query term coverage (fraction of unique query tokens present)
    2. Phrase/bigram proximity bonus (rewards exact technical phrases & numbers)
    3. Heading match bonus (boosts chunks whose section heading matches the question)
    4. Normalized dense + BM25 + RRF prior signals
    """

    def rerank(self, query: str, candidates: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
        if not candidates:
            return []

        q_tokens = tokenize(query)
        q_unique = set(q_tokens)
        q_bigrams = {f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)}
        q_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", query))
        q_norm = _normalize_text(query)

        rescored: List[RetrievedChunk] = []
        for cand in candidates:
            text_norm = _normalize_text(cand.content)
            heading_norm = _normalize_text(cand.section_heading)
            c_tokens = set(tokenize(cand.content))
            h_tokens = set(tokenize(cand.section_heading))

            coverage = (len(q_unique & c_tokens) / len(q_unique)) if q_unique else 0.0
            heading_cov = (len(q_unique & h_tokens) / len(q_unique)) if q_unique else 0.0
            bigram_hits = sum(1 for bg in q_bigrams if bg in text_norm)
            bigram_score = (bigram_hits / len(q_bigrams)) if q_bigrams else 0.0
            exact_phrase = 1.0 if (len(q_norm) > 6 and q_norm in text_norm) else 0.0
            num_bonus = (len(q_nums & set(re.findall(r"\b\d+(?:\.\d+)?\b", text_norm))) / len(q_nums)) if q_nums else 0.0

            # Absolute bounded normalization prevents rank-1 noise from inflating to 1.0
            bm25_abs = cand.bm25_score / (cand.bm25_score + 4.0) if cand.bm25_score > 0 else 0.0
            rrf_abs = min(1.0, cand.rrf_score / 0.01639) if cand.rrf_score > 0 else 0.0
            dense_norm = max(0.0, min(1.0, cand.dense_score))

            # Penalize very noisy tiny fragments unless they strongly match
            length_factor = 1.0 if len(cand.content) >= 90 else 0.78

            # Calibrated [0, 1] rerank confidence score
            raw = (
                0.38 * coverage
                + 0.14 * heading_cov
                + 0.12 * bigram_score
                + 0.08 * exact_phrase
                + 0.04 * num_bonus
                + 0.10 * dense_norm
                + 0.09 * bm25_abs
                + 0.05 * rrf_abs
            )
            if heading_norm and coverage >= 0.35 and any(tok in heading_norm for tok in q_unique):
                raw += 0.04

            score = round(min(1.0, max(0.0, raw * length_factor)), 4)
            updated = cand.model_copy(update={"rerank_score": score, "final_score": score})
            rescored.append(updated)

        rescored.sort(key=lambda c: (c.rerank_score, c.rrf_score, c.dense_score), reverse=True)
        return rescored[:top_k]


class CrossEncoderReranker(BaseReranker):
    """Optional HuggingFace cross-encoder reranker (e.g. BAAI/bge-reranker-base)."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base"):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name)

    def rerank(self, query: str, candidates: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
        if not candidates:
            return []
        pairs = [(query, c.content) for c in candidates]
        raw_scores = self.model.predict(pairs)
        rescored = []
        for c, rs in zip(candidates, raw_scores):
            prob = round(1.0 / (1.0 + math.exp(-float(rs))), 4)
            rescored.append(c.model_copy(update={"rerank_score": prob, "final_score": prob}))
        rescored.sort(key=lambda x: x.rerank_score, reverse=True)
        return rescored[:top_k]


class CohereReranker(BaseReranker):
    """Hosted Cohere Rerank API provider (requires COHERE_API_KEY)."""

    def __init__(self, api_key: str, model_name: str = "rerank-english-v3.0"):
        self.api_key = api_key
        self.model_name = model_name

    def rerank(self, query: str, candidates: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
        if not candidates:
            return []
        import httpx

        resp = httpx.post(
            "https://api.cohere.com/v2/rerank",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model_name,
                "query": query,
                "documents": [c.content for c in candidates],
                "top_n": min(top_k, len(candidates)),
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        rescored = []
        for item in results:
            idx = int(item["index"])
            sc = round(float(item["relevance_score"]), 4)
            c = candidates[idx]
            rescored.append(c.model_copy(update={"rerank_score": sc, "final_score": sc}))
        return rescored[:top_k]


def build_reranker(settings: Settings) -> BaseReranker:
    provider = settings.retrieval.reranker_provider.lower()
    if provider == "cross_encoder":
        try:
            return CrossEncoderReranker(settings.retrieval.reranker_model)
        except Exception:
            return HybridLocalReranker()
    if provider == "cohere" and settings.cohere_api_key:
        try:
            return CohereReranker(settings.cohere_api_key)
        except Exception:
            return HybridLocalReranker()
    return HybridLocalReranker()
