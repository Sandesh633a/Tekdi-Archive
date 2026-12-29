"""Configuration loader combining YAML settings with environment overrides."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent


class AppConfig(BaseModel):
    name: str = "Tekdi Configurable RAG Assistant"
    host: str = "0.0.0.0"
    port: int = 8000
    data_dir: str = "data"
    db_path: str = "data/rag_assistant.db"
    skills_dir: str = "skills"
    companion_skill_dir: str = "companion_skill"
    log_level: str = "INFO"


class IngestionConfig(BaseModel):
    chunk_size: int = 800
    chunk_overlap: int = 140
    respect_headings: bool = True
    preserve_tables: bool = True
    max_table_chars: int = 1800
    min_chunk_chars: int = 40


class RetrievalConfig(BaseModel):
    default_collection: str = "default"
    default_top_k: int = 5
    candidate_pool_size: int = 20
    rrf_k: int = 60
    dense_weight: float = 0.55
    bm25_weight: float = 0.45
    enable_reranker: bool = True
    reranker_provider: str = "hybrid_local"
    reranker_model: str = "BAAI/bge-reranker-base"
    embedding_provider: str = "local_tfidf_hash"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 384
    min_evidence_score: float = 0.26
    enable_query_rewrite: bool = True


class GenerationConfig(BaseModel):
    provider: str = "local_extractive"
    model: str = "local-grounded-v1"
    temperature: float = 0.1
    max_tokens: int = 700
    openai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-3-5-sonnet-20241022"
    gemini_model: str = "gemini-2.0-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"
    refusal_message: str = (
        "Not found in the documents. I could not locate sufficient evidence "
        "in the selected collection to answer this question accurately."
    )


class SkillsConfig(BaseModel):
    hot_reload: bool = True
    auto_select_threshold: float = 0.14


class MCPConfig(BaseModel):
    server_name: str = "tekdi-rag-mcp"
    http_host: str = "0.0.0.0"
    http_port: int = 8001
    http_path: str = "/mcp"
    require_auth: bool = True


class Settings(BaseModel):
    app: AppConfig = Field(default_factory=AppConfig)
    ingestion: IngestionConfig = Field(default_factory=IngestionConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    pricing_per_1k_tokens: Dict[str, Dict[str, float]] = Field(
        default_factory=lambda: {
            "local_extractive": {"input": 0.0, "output": 0.0},
            "openai": {"input": 0.00015, "output": 0.00060},
            "anthropic": {"input": 0.003, "output": 0.015},
            "gemini": {"input": 0.00010, "output": 0.00040},
            "ollama": {"input": 0.0, "output": 0.0},
        }
    )
    skills: SkillsConfig = Field(default_factory=SkillsConfig)
    mcp: MCPConfig = Field(default_factory=MCPConfig)

    # Secrets loaded strictly from environment variables
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    cohere_api_key: Optional[str] = None
    mcp_auth_token: str = "change-me-local-dev-token"

    def resolve_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (BASE_DIR / p).resolve()

    def estimate_cost(self, provider: str, input_tokens: int, output_tokens: int) -> float:
        rates = self.pricing_per_1k_tokens.get(provider, {"input": 0.0, "output": 0.0})
        cost = (input_tokens / 1000.0) * rates.get("input", 0.0)
        cost += (output_tokens / 1000.0) * rates.get("output", 0.0)
        return round(cost, 6)


def load_settings(config_path: Optional[str] = None) -> Settings:
    """Load YAML configuration and apply environment variable overrides."""
    load_dotenv(BASE_DIR / ".env", override=False)

    cfg_path_str = config_path or os.getenv("RAG_CONFIG_PATH", str(BASE_DIR / "config.yaml"))
    cfg_path = Path(cfg_path_str)
    if not cfg_path.is_absolute():
        cfg_path = BASE_DIR / cfg_path

    raw: Dict[str, Any] = {}
    if cfg_path.exists():
        with cfg_path.open("r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

    settings = Settings(**raw)

    # Environment variable overrides (no hard-coded secrets)
    if os.getenv("LLM_PROVIDER"):
        settings.generation.provider = os.environ["LLM_PROVIDER"].strip()
    if os.getenv("LLM_MODEL"):
        settings.generation.model = os.environ["LLM_MODEL"].strip()
    if os.getenv("EMBEDDING_PROVIDER"):
        settings.retrieval.embedding_provider = os.environ["EMBEDDING_PROVIDER"].strip()
    if os.getenv("OLLAMA_BASE_URL"):
        settings.generation.ollama_base_url = os.environ["OLLAMA_BASE_URL"].strip()
    if os.getenv("DB_PATH"):
        settings.app.db_path = os.environ["DB_PATH"].strip()
    if os.getenv("SKILLS_DIR"):
        settings.app.skills_dir = os.environ["SKILLS_DIR"].strip()

    settings.openai_api_key = os.getenv("OPENAI_API_KEY") or None
    settings.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY") or None
    settings.gemini_api_key = os.getenv("GEMINI_API_KEY") or None
    settings.cohere_api_key = os.getenv("COHERE_API_KEY") or None
    settings.mcp_auth_token = os.getenv("MCP_AUTH_TOKEN") or "change-me-local-dev-token"

    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
