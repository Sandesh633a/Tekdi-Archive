"""Pure-Python BM25Okapi lexical retriever (zero extra runtime dependency)."""

from __future__ import annotations

import math
from collections import Counter
from typing import List, Tuple

from app.retrieval.embeddings import tokenize


class BM25Index:
    """Standard Okapi BM25 scoring over tokenized chunk texts."""

    def __init__(self, corpus_texts: List[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_tokens: List[List[str]] = [tokenize(t) for t in corpus_texts]
        self.doc_tf: List[Counter[str]] = [Counter(toks) for toks in self.doc_tokens]
        self.doc_lens: List[int] = [len(toks) for toks in self.doc_tokens]
        self.n_docs = len(self.doc_tokens)
        self.avgdl = (sum(self.doc_lens) / self.n_docs) if self.n_docs > 0 else 1.0

        self.df: Counter[str] = Counter()
        for tf in self.doc_tf:
            for term in tf:
                self.df[term] += 1

        self.idf = {
            term: math.log(((self.n_docs - freq + 0.5) / (freq + 0.5)) + 1.0)
            for term, freq in self.df.items()
        }

    def score_all(self, query: str) -> List[float]:
        q_tokens = tokenize(query)
        if not q_tokens or self.n_docs == 0:
            return [0.0] * self.n_docs

        scores = [0.0] * self.n_docs
        for idx in range(self.n_docs):
            dl = self.doc_lens[idx]
            tf_map = self.doc_tf[idx]
            denom_base = self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
            s = 0.0
            for qt in q_tokens:
                tf = tf_map.get(qt, 0)
                if tf > 0:
                    idf = self.idf.get(qt, 0.0)
                    s += idf * (tf * (self.k1 + 1.0)) / (tf + denom_base)
            scores[idx] = s
        return scores

    def top_k(self, query: str, k: int) -> List[Tuple[int, float]]:
        scores = self.score_all(query)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        return [(idx, sc) for idx, sc in ranked[:k] if sc > 0.0]
