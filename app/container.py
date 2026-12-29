"""Dependency container wiring all RAG subsystems cleanly."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.config import Settings, get_settings
from app.db import Database
from app.generation.llm import LLMClient
from app.generation.service import RAGService
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.embeddings import BaseEmbedder, build_embedder
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.reranker import BaseReranker, build_reranker
from app.skills.manager import SkillManager


@dataclass
class AppContainer:
    settings: Settings
    db: Database
    embedder: BaseEmbedder
    reranker: BaseReranker
    retriever: HybridRetriever
    ingestion: IngestionPipeline
    skills: SkillManager
    llm: LLMClient
    rag: RAGService


def build_container(settings: Optional[Settings] = None) -> AppContainer:
    cfg = settings or get_settings()
    db_path = cfg.resolve_path(cfg.app.db_path)
    skills_dir = cfg.resolve_path(cfg.app.skills_dir)

    db = Database(db_path)
    embedder = build_embedder(cfg)
    reranker = build_reranker(cfg)
    retriever = HybridRetriever(cfg, db, embedder, reranker)
    ingestion = IngestionPipeline(cfg, db, embedder)
    skills = SkillManager(
        skills_dir=skills_dir,
        hot_reload=cfg.skills.hot_reload,
        auto_select_threshold=cfg.skills.auto_select_threshold,
    )
    llm = LLMClient(cfg)
    rag = RAGService(cfg, db, retriever, skills, llm)

    return AppContainer(
        settings=cfg,
        db=db,
        embedder=embedder,
        reranker=reranker,
        retriever=retriever,
        ingestion=ingestion,
        skills=skills,
        llm=llm,
        rag=rag,
    )
