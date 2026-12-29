"""Hybrid retrieval with vectorized cosine similarity, cached BM25 index, RRF fusion, and reranking."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np

from app.config import Settings
from app.db import Database
from app.logging_utils import get_logger, log_event
from app.models import MetadataFilters, RetrievedChunk
from app.retrieval.bm25 import BM25Index
from app.retrieval.embeddings import BaseEmbedder
from app.retrieval.reranker import BaseReranker

logger = get_logger("retriever")

RetrievalMode = Literal["dense", "hybrid", "hybrid_rerank"]


@dataclass
class _CachedCorpusSlice:
    db_version: str
    chunks: List[dict]
    vector_matrix: Optional[np.ndarray]  # shape (N, D) float32 normalized
    vector_indices: List[int]            # row index -> chunk index mapping
    bm25: BM25Index


class HybridRetriever:
    """Supports ablation modes: dense-only, hybrid (BM25 + dense via RRF), and hybrid + rerank.

    Performance optimizations for 1,000+ page corpora:
    - Single NumPy matrix-vector multiply (`mat @ q_vec`) instead of Python per-chunk dot loop.
    - Thread-safe cache of BM25 index + stacked vector matrix per filter slice, automatically
      invalidated whenever `db.version` changes (add / update / delete).
    """

    def __init__(
        self,
        settings: Settings,
        db: Database,
        embedder: BaseEmbedder,
        reranker: BaseReranker,
    ):
        self.settings = settings
        self.db = db
        self.embedder = embedder
        self.reranker = reranker
        self._cache_lock = threading.RLock()
        self._cache: Dict[Tuple[Optional[str], Optional[str], Optional[str], Optional[str]], _CachedCorpusSlice] = {}

    def invalidate_cache(self) -> None:
        with self._cache_lock:
            self._cache.clear()

    def _get_slice(
        self,
        col_filter: Optional[str],
        source: Optional[str],
        date_from: Optional[str],
        date_to: Optional[str],
    ) -> _CachedCorpusSlice:
        key = (col_filter, source, date_from, date_to)
        cur_ver = self.db.version
        with self._cache_lock:
            cached = self._cache.get(key)
            if cached and cached.db_version == cur_ver:
                return cached

        chunks, vectors = self.db.get_chunks(
            collection=col_filter,
            source=source,
            date_from=date_from,
            date_to=date_to,
        )

        # Stack valid vectors into a contiguous float32 matrix for fast BLAS dot product
        valid_vecs: List[np.ndarray] = []
        valid_indices: List[int] = []
        for idx, vec in enumerate(vectors):
            if vec is not None and vec.ndim == 1:
                valid_vecs.append(vec)
                valid_indices.append(idx)

        matrix = np.vstack(valid_vecs).astype(np.float32) if valid_vecs else None
        bm25 = BM25Index([c["content"] for c in chunks])
        entry = _CachedCorpusSlice(
            db_version=cur_ver,
            chunks=chunks,
            vector_matrix=matrix,
            vector_indices=valid_indices,
            bm25=bm25,
        )

        with self._cache_lock:
            # Cap cache size cleanly to prevent unbounded memory growth under arbitrary filters
            if len(self._cache) >= 32:
                self._cache.clear()
            self._cache[key] = entry
        return entry

    def search(
        self,
        query: str,
        collection: Optional[str] = None,
        top_k: Optional[int] = None,
        filters: Optional[MetadataFilters] = None,
        mode: RetrievalMode = "hybrid_rerank",
    ) -> List[RetrievedChunk]:
        k = top_k or self.settings.retrieval.default_top_k
        pool = max(self.settings.retrieval.candidate_pool_size, k * 3)
        rrf_k = self.settings.retrieval.rrf_k

        # Resolve effective metadata filters
        col_filter = (filters.collection if filters and filters.collection else collection)
        if col_filter and col_filter.lower() in {"all", "*", ""}:
            col_filter = None

        src_filter = filters.source.strip() if (filters and filters.source) else None
        date_from = filters.date_from.strip() if (filters and filters.date_from) else None
        date_to = filters.date_to.strip() if (filters and filters.date_to) else None

        corpus = self._get_slice(col_filter, src_filter, date_from, date_to)
        chunks = corpus.chunks
        if not chunks:
            return []

        n = len(chunks)

        # 1. Vectorized dense cosine similarity
        q_vec = self.embedder.embed_query(query).astype(np.float32)
        dense_scores = np.zeros(n, dtype=np.float32)
        if corpus.vector_matrix is not None:
            if corpus.vector_matrix.shape[1] == q_vec.shape[0]:
                sims = corpus.vector_matrix @ q_vec
                dense_scores[corpus.vector_indices] = sims
            else:
                log_event(
                    logger,
                    "Embedding dimension mismatch; re-index corpus after changing embedding provider",
                    stored_dim=int(corpus.vector_matrix.shape[1]),
                    query_dim=int(q_vec.shape[0]),
                )

        dense_ranked = np.argsort(-dense_scores)[:pool].tolist()

        # Mode: baseline dense-only
        if mode == "dense":
            results = []
            for i in dense_ranked[:k]:
                ds = round(max(0.0, float(dense_scores[i])), 4)
                results.append(self._to_retrieved(chunks[i], dense=ds, bm25=0.0, rrf=0.0, rerank=0.0, final=ds))
            return results

        # 2. Cached BM25 lexical search
        bm25_scores = corpus.bm25.score_all(query)
        bm25_ranked = sorted(range(n), key=lambda i: bm25_scores[i], reverse=True)
        bm25_top = [i for i in bm25_ranked[:pool] if bm25_scores[i] > 0.0]

        # 3. Reciprocal Rank Fusion (RRF)
        dense_rank_map: Dict[int, int] = {idx: rank + 1 for rank, idx in enumerate(dense_ranked)}
        bm25_rank_map: Dict[int, int] = {idx: rank + 1 for rank, idx in enumerate(bm25_top)}
        candidate_indices = set(dense_ranked) | set(bm25_top)

        w_dense = self.settings.retrieval.dense_weight
        w_bm25 = self.settings.retrieval.bm25_weight

        rrf_scores: Dict[int, float] = {}
        for idx in candidate_indices:
            score = 0.0
            if idx in dense_rank_map:
                score += w_dense * (1.0 / (rrf_k + dense_rank_map[idx]))
            if idx in bm25_rank_map:
                score += w_bm25 * (1.0 / (rrf_k + bm25_rank_map[idx]))
            rrf_scores[idx] = score

        fused_ranked = sorted(candidate_indices, key=lambda i: rrf_scores[i], reverse=True)[:pool]
        fused_chunks = [
            self._to_retrieved(
                chunks[i],
                dense=round(max(0.0, float(dense_scores[i])), 4),
                bm25=round(bm25_scores[i], 4),
                rrf=round(rrf_scores[i], 6),
                rerank=0.0,
                final=round(rrf_scores[i], 6),
            )
            for i in fused_ranked
        ]

        # Mode: hybrid (no rerank)
        if mode == "hybrid" or not self.settings.retrieval.enable_reranker:
            return fused_chunks[:k]

        # 4. Reranking step on fused candidates
        return self.reranker.rerank(query=query, candidates=fused_chunks, top_k=k)

    @staticmethod
    def _to_retrieved(
        ch: dict,
        dense: float,
        bm25: float,
        rrf: float,
        rerank: float,
        final: float,
    ) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=ch["chunk_id"],
            doc_id=ch["doc_id"],
            source_file=ch["source_file"],
            page=ch["page"],
            section_heading=ch["section_heading"],
            collection=ch["collection"],
            ingest_date=ch["ingest_date"],
            content=ch["content"],
            citation=f"[{ch['source_file']}, p.{ch['page']}]",
            dense_score=dense,
            bm25_score=bm25,
            rrf_score=rrf,
            rerank_score=rerank,
            final_score=final,
            has_table=bool(ch.get("has_table", False)),
        )
