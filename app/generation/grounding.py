"""Grounding prompt builder, citation extraction, and explicit refusal gate."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from app.models import ChatMessage, Citation, RetrievedChunk, SkillInfo
from app.retrieval.embeddings import tokenize

BASE_SYSTEM_PROMPT = (
    "You are an enterprise RAG assistant. Answer strictly and ONLY using the retrieved document excerpts below. "
    "Attach inline citations in the exact format [source_file, p.N] after every factual claim. "
    "If the retrieved excerpts do not contain enough evidence to answer the question, respond strictly with: "
    "'Not found in the documents.'"
)


def build_grounded_prompts(
    question: str,
    chunks: List[RetrievedChunk],
    skill: Optional[SkillInfo],
    history: List[ChatMessage],
) -> Tuple[str, str]:
    sys_parts = [BASE_SYSTEM_PROMPT]
    if skill and skill.system_prompt:
        sys_parts.append(f"\n--- SKILL: {skill.name} ---\n{skill.system_prompt}")
    if skill and skill.output_format:
        sys_parts.append(f"\n--- OUTPUT FORMAT ---\n{skill.output_format}")
    system_prompt = "\n".join(sys_parts)

    ctx_blocks = []
    for i, ch in enumerate(chunks, start=1):
        ctx_blocks.append(
            f"[Chunk {i}] Source: {ch.citation} | Section: {ch.section_heading} | Score: {ch.final_score:.3f}\n"
            f"{ch.content}"
        )

    hist_str = ""
    if history:
        recent = history[-4:]
        hist_str = "Recent Conversation:\n" + "\n".join(f"{m.role.title()}: {m.content[:240]}" for m in recent) + "\n\n"

    user_prompt = (
        f"{hist_str}"
        f"Retrieved Evidence:\n" + "\n\n".join(ctx_blocks) + "\n\n"
        f"Question: {question}\n"
        f"Provide a grounded, cited answer."
    )
    return system_prompt, user_prompt


def should_refuse(
    question: str,
    chunks: List[RetrievedChunk],
    min_evidence_score: float,
    mode: str = "hybrid_rerank",
) -> Tuple[bool, str]:
    """Explicit refusal safeguard preventing hallucination on out-of-corpus questions."""
    if not chunks:
        return True, "no chunks retrieved"

    top = chunks[0]
    q_tokens = set(tokenize(question))
    top_tokens = set(tokenize(top.content))
    all_ctx_text = " ".join(c.content for c in chunks[:3])
    ctx_tokens = set(tokenize(all_ctx_text))
    top_overlap = (len(q_tokens & top_tokens) / len(q_tokens)) if q_tokens else 0.0
    lexical_overlap = (len(q_tokens & ctx_tokens) / len(q_tokens)) if q_tokens else 0.0

    # Different retrieval modes produce scores on different scales
    if mode == "dense":
        if top.dense_score < 0.14 or top_overlap < 0.34:
            return True, f"dense_score={top.dense_score:.3f}, top_overlap={top_overlap:.2f}"
        return False, "sufficient dense evidence"

    if mode == "hybrid":
        if top.dense_score < 0.14 and top.bm25_score < 1.8:
            return True, f"low hybrid evidence (dense={top.dense_score:.3f}, bm25={top.bm25_score:.2f})"
        if top_overlap < 0.36 and lexical_overlap < 0.45:
            return True, f"low lexical overlap (top={top_overlap:.2f}, global={lexical_overlap:.2f})"
        return False, "sufficient hybrid evidence"

    # hybrid_rerank calibrated [0, 1] score
    if top.rerank_score < min_evidence_score:
        return True, f"rerank_score={top.rerank_score:.3f} < threshold={min_evidence_score:.3f}"
    if top_overlap < 0.40 and lexical_overlap < 0.48:
        return True, f"weak keyword coverage (top={top_overlap:.2f}, global={lexical_overlap:.2f})"
    return False, "sufficient evidence"


def extract_citations(answer: str, chunks: List[RetrievedChunk]) -> List[Citation]:
    """Extract unique cited chunks matching inline [source_file, p.N] markers."""
    found_markers = set(re.findall(r"\[([^\]\n]+,\s*p\.\d+)\]", answer))
    citations: List[Citation] = []
    seen_chunk_ids = set()

    for ch in chunks:
        bare = ch.citation.strip("[]")
        if (bare in found_markers or not found_markers) and ch.chunk_id not in seen_chunk_ids:
            if found_markers and bare not in found_markers:
                continue
            seen_chunk_ids.add(ch.chunk_id)
            excerpt = re.sub(r"\s+", " ", ch.content).strip()[:280]
            citations.append(
                Citation(
                    index=len(citations) + 1,
                    citation=ch.citation,
                    source_file=ch.source_file,
                    page=ch.page,
                    section_heading=ch.section_heading,
                    collection=ch.collection,
                    chunk_id=ch.chunk_id,
                    score=ch.final_score,
                    excerpt=excerpt,
                )
            )
    return citations
