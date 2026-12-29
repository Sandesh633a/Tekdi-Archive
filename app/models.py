"""Pydantic data models shared across ingestion, retrieval, generation, API, and MCP."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class MetadataFilters(BaseModel):
    collection: Optional[str] = None
    source: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None


class ChunkRecord(BaseModel):
    chunk_id: str
    doc_id: str
    source_file: str
    page: int = 1
    section_heading: str = "General"
    collection: str = "default"
    ingest_date: str
    chunk_index: int = 0
    content: str
    has_table: bool = False
    token_estimate: int = 0


class RetrievedChunk(BaseModel):
    chunk_id: str
    doc_id: str
    source_file: str
    page: int
    section_heading: str
    collection: str
    ingest_date: str
    content: str
    citation: str
    dense_score: float = 0.0
    bm25_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    final_score: float = 0.0
    has_table: bool = False


class DocumentInfo(BaseModel):
    doc_id: str
    source_file: str
    file_type: str
    collection: str
    content_hash: str
    chunk_count: int
    page_count: int
    ingest_date: str
    updated_at: str
    file_size_bytes: int = 0


class IngestResult(BaseModel):
    status: Literal["indexed", "updated", "skipped_duplicate", "error"]
    doc_id: Optional[str] = None
    source_file: str
    collection: str
    chunk_count: int = 0
    page_count: int = 0
    message: str = ""


class SkillInfo(BaseModel):
    name: str
    description: str
    system_prompt: str = ""
    output_format: str = ""
    retrieval: Dict[str, Any] = Field(default_factory=dict)
    keywords: List[str] = Field(default_factory=list)
    instructions: str = ""
    references: List[str] = Field(default_factory=list)
    path: str = ""
    last_modified: float = 0.0


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    collection: Optional[str] = None
    skill: Optional[str] = "auto"
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    filters: Optional[MetadataFilters] = None
    history: List[ChatMessage] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    collection: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=30)
    filters: Optional[MetadataFilters] = None
    mode: Literal["dense", "hybrid", "hybrid_rerank"] = "hybrid_rerank"


class Citation(BaseModel):
    index: int
    citation: str
    source_file: str
    page: int
    section_heading: str
    collection: str
    chunk_id: str
    score: float
    excerpt: str


class AskResponse(BaseModel):
    trace_id: str
    conversation_id: str
    question: str
    rewritten_query: str
    answer: str
    refused: bool
    skill_used: str
    skill_selection_reason: str
    provider: str
    model: str
    collection: str
    citations: List[Citation]
    retrieved_chunks: List[RetrievedChunk]
    latency_ms: float
    ttft_ms: float
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


class FeedbackRequest(BaseModel):
    trace_id: str
    rating: Literal["up", "down"]
    comment: Optional[str] = ""
    question: Optional[str] = ""
    answer: Optional[str] = ""
    skill_used: Optional[str] = ""
    collection: Optional[str] = ""


class CollectionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    description: Optional[str] = ""
