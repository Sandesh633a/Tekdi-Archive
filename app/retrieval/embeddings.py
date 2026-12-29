"""Pluggable dense embedding providers (offline local, sentence-transformers, OpenAI, Ollama)."""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from collections import Counter
from typing import List

import httpx
import numpy as np

from app.config import Settings
from app.logging_utils import get_logger, log_event

logger = get_logger("embeddings")

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-/.]*")
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "for", "from",
    "has", "have", "how", "in", "is", "it", "of", "on", "or", "that", "the", "this",
    "to", "was", "were", "what", "when", "where", "which", "who", "will", "with",
    "would", "could", "should", "can", "does", "do", "did", "about", "into", "over",
    "under", "your", "our", "their", "there", "please", "tell", "give", "show",
    "explain", "describe", "list", "know", "need", "want", "find", "me", "us", "you",
    "we", "my", "any", "all", "some", "per", "than", "then", "also", "very", "just",
    "really", "much", "many",
}


def tokenize(text: str) -> List[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS and len(t) > 1]


def _stable_hash_bucket(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little", signed=False)
    bucket = val % dim
    sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
    return bucket, sign


class BaseEmbedder(ABC):
    dim: int

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> np.ndarray:
        raise NotImplementedError

    def embed_query(self, query: str) -> np.ndarray:
        return self.embed_documents([query])[0]


class LocalFeatureHashEmbedder(BaseEmbedder):
    """Deterministic zero-dependency 384-dim dense embedder using signed feature hashing.

    Combines normalized word unigrams, word bigrams, and character 3-4 grams so
    morphological variants, acronyms, and compound technical terms retain cosine similarity
    completely offline without downloading large models.
    """

    def __init__(self, dim: int = 384):
        self.dim = dim

    def _encode_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self.dim, dtype=np.float32)
        tokens = tokenize(text)
        if not tokens:
            return vec

        counts = Counter(tokens)
        # Word unigrams (sublinear TF)
        for tok, cnt in counts.items():
            w = 1.0 + math.log(cnt)
            b, s = _stable_hash_bucket(f"u:{tok}", self.dim)
            vec[b] += s * w
            # Character 3-grams and 4-grams help match stems / typos / compound IDs
            if len(tok) >= 4:
                padded = f"<{tok}>"
                n_grams = [padded[i : i + 3] for i in range(len(padded) - 2)]
                ng_weight = 0.25 * w / max(1.0, math.sqrt(len(n_grams)))
                for ng in n_grams:
                    nb, ns = _stable_hash_bucket(f"c3:{ng}", self.dim)
                    vec[nb] += ns * ng_weight

        # Word bigrams capture phrase semantics
        for i in range(len(tokens) - 1):
            bg = f"{tokens[i]}_{tokens[i + 1]}"
            b, s = _stable_hash_bucket(f"b:{bg}", self.dim)
            vec[b] += s * 0.7

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._encode_one(t) for t in texts]).astype(np.float32)


class SentenceTransformerEmbedder(BaseEmbedder):
    """Local HuggingFace sentence-transformers embedder (e.g. BAAI/bge-m3)."""

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)
        self.dim = int(self.model.get_sentence_embedding_dimension())

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        vecs = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


class OpenAIEmbedder(BaseEmbedder):
    """Hosted OpenAI embeddings via REST."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.api_key = api_key
        self.model = model
        self.dim = 1536 if "small" in model else 3072

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        resp = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": self.model, "input": texts},
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        arr = np.array([item["embedding"] for item in data], dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.dim = int(arr.shape[1])
        return arr / norms


class OllamaEmbedder(BaseEmbedder):
    """Local Ollama embeddings via HTTP."""

    def __init__(self, base_url: str, model: str = "nomic-embed-text"):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dim = 768

    def embed_documents(self, texts: List[str]) -> np.ndarray:
        vecs = []
        for t in texts:
            resp = httpx.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": t},
                timeout=30.0,
            )
            resp.raise_for_status()
            vecs.append(resp.json()["embedding"])
        arr = np.array(vecs, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.dim = int(arr.shape[1])
        return arr / norms


def build_embedder(settings: Settings) -> BaseEmbedder:
    provider = settings.retrieval.embedding_provider.lower()
    if provider == "sentence_transformers":
        return SentenceTransformerEmbedder(settings.retrieval.embedding_model)
    if provider == "openai":
        if settings.openai_api_key:
            return OpenAIEmbedder(settings.openai_api_key)
        log_event(logger, "OPENAI_API_KEY missing; falling back to local_tfidf_hash embedder")
    if provider == "ollama":
        return OllamaEmbedder(settings.generation.ollama_base_url)
    return LocalFeatureHashEmbedder(dim=settings.retrieval.embedding_dim)
