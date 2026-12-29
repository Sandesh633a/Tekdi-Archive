"""End-to-end RAG orchestration service shared by REST API, Streaming UI, MCP, and Eval."""

from __future__ import annotations

import time
import uuid
from typing import Iterator, List, Optional, Tuple

from app.config import Settings
from app.db import Database, utc_now_iso
from app.generation.grounding import build_grounded_prompts, extract_citations, should_refuse
from app.generation.llm import LLMClient, estimate_tokens
from app.logging_utils import get_logger, log_event
from app.models import (
    AskRequest,
    AskResponse,
    ChatMessage,
    MetadataFilters,
    RetrievedChunk,
)
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.query_rewriter import rewrite_query
from app.skills.manager import SkillManager

logger = get_logger("rag_service")


class RAGService:
    """Single source of truth for retrieval, skill routing, grounding, tracing, and streaming."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        retriever: HybridRetriever,
        skill_manager: SkillManager,
        llm: LLMClient,
    ):
        self.settings = settings
        self.db = db
        self.retriever = retriever
        self.skill_manager = skill_manager
        self.llm = llm

    def _prepare(
        self, req: AskRequest
    ) -> Tuple[str, str, str, str, Optional[object], str, List[RetrievedChunk], str, str, bool, str, float]:
        t0 = time.perf_counter()
        trace_id = str(uuid.uuid4())
        conversation_id = self.db.ensure_conversation(
            req.conversation_id, collection=req.collection or self.settings.retrieval.default_collection
        )

        # Combine passed history with stored conversation history if available
        history: List[ChatMessage] = list(req.history)
        if not history and req.conversation_id:
            stored = self.db.get_conversation_messages(req.conversation_id, limit=8)
            history = [ChatMessage(role=m["role"], content=m["content"]) for m in stored if m["role"] in {"user", "assistant"}]

        # 1. Skill selection (explicit or auto-matched)
        skill, skill_reason = self.skill_manager.select_skill(req.question, req.skill)
        skill_name = skill.name if skill else "default"

        # 2. Apply skill retrieval overrides (explicit named collection from user wins; 'all'/empty defers to skill)
        skill_ret = skill.retrieval if skill else {}
        req_col = req.collection.strip() if req.collection else ""
        if req_col and req_col.lower() not in {"all", "*"}:
            effective_collection = req_col
        elif skill_ret.get("collection"):
            effective_collection = str(skill_ret["collection"]).strip()
        elif req.filters and req.filters.collection and req.filters.collection.lower() not in {"all", "*"}:
            effective_collection = req.filters.collection
        else:
            effective_collection = req_col or self.settings.retrieval.default_collection

        effective_top_k = req.top_k or int(skill_ret.get("top_k") or self.settings.retrieval.default_top_k)
        effective_threshold = float(
            skill_ret.get("min_evidence_score") or self.settings.retrieval.min_evidence_score
        )
        filters = req.filters or MetadataFilters()
        skill_filters = skill_ret.get("filters") if isinstance(skill_ret.get("filters"), dict) else {}
        filter_updates = {}
        for fkey in ("source", "date_from", "date_to"):
            if not getattr(filters, fkey, None) and skill_filters.get(fkey):
                filter_updates[fkey] = str(skill_filters[fkey]).strip()
        if filter_updates:
            filters = filters.model_copy(update=filter_updates)

        # 3. Follow-up query rewriting
        rewritten = (
            rewrite_query(req.question, history)
            if self.settings.retrieval.enable_query_rewrite
            else req.question
        )

        # 4. Hybrid retrieval + RRF + Reranking
        chunks = self.retriever.search(
            query=rewritten,
            collection=effective_collection,
            top_k=effective_top_k,
            filters=filters,
            mode=req.mode,
        )

        # 5. Grounding & refusal check
        refused, refusal_reason = should_refuse(
            question=rewritten,
            chunks=chunks,
            min_evidence_score=effective_threshold,
            mode=req.mode,
        )

        sys_prompt, user_prompt = build_grounded_prompts(req.question, chunks, skill, history)
        prep_ms = (time.perf_counter() - t0) * 1000.0
        return (
            trace_id,
            conversation_id,
            rewritten,
            effective_collection,
            skill,
            skill_reason,
            chunks,
            sys_prompt,
            user_prompt,
            refused,
            refusal_reason,
            prep_ms,
        )

    def ask(self, req: AskRequest, persist_chat: bool = True) -> AskResponse:
        t_start = time.perf_counter()
        (
            trace_id,
            conversation_id,
            rewritten,
            effective_collection,
            skill,
            skill_reason,
            chunks,
            sys_prompt,
            user_prompt,
            refused,
            refusal_reason,
            _,
        ) = self._prepare(req)

        skill_name = skill.name if skill else "default"

        if refused:
            answer = self.settings.generation.refusal_message
            ttft_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        else:
            ttft_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            answer = self.llm.generate(req.question, sys_prompt, user_prompt, chunks, skill)

        latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        citations = [] if refused else extract_citations(answer, chunks)

        in_tokens = estimate_tokens(sys_prompt + "\n" + user_prompt) if not refused else estimate_tokens(req.question)
        out_tokens = estimate_tokens(answer)
        provider = self.llm.active_provider
        model = self.llm.active_model
        cost = self.settings.estimate_cost(provider, in_tokens, out_tokens)

        if persist_chat:
            self.db.add_message(conversation_id, "user", req.question)
            self.db.add_message(
                conversation_id,
                "assistant",
                answer,
                trace_id=trace_id,
                citations=[c.model_dump() for c in citations],
            )

        self.db.save_trace(
            {
                "trace_id": trace_id,
                "conversation_id": conversation_id,
                "question": req.question,
                "rewritten_query": rewritten,
                "collection": effective_collection,
                "skill_used": skill_name,
                "skill_reason": skill_reason,
                "mode": req.mode,
                "provider": provider,
                "model": model,
                "refused": refused,
                "retrieved_chunks": [
                    {
                        "chunk_id": c.chunk_id,
                        "citation": c.citation,
                        "section_heading": c.section_heading,
                        "dense_score": c.dense_score,
                        "bm25_score": c.bm25_score,
                        "rrf_score": c.rrf_score,
                        "rerank_score": c.rerank_score,
                        "final_score": c.final_score,
                    }
                    for c in chunks
                ],
                "prompt_preview": (sys_prompt + "\n\n" + user_prompt)[:1200],
                "answer": answer,
                "latency_ms": latency_ms,
                "ttft_ms": ttft_ms,
                "input_tokens": in_tokens,
                "output_tokens": out_tokens,
                "estimated_cost_usd": cost,
                "created_at": utc_now_iso(),
            }
        )

        log_event(
            logger,
            "RAG query completed",
            trace_id=trace_id,
            collection=effective_collection,
            skill=skill_name,
            mode=req.mode,
            refused=refused,
            reason=refusal_reason if refused else "grounded",
            chunks=len(chunks),
            latency_ms=latency_ms,
            cost_usd=cost,
        )

        return AskResponse(
            trace_id=trace_id,
            conversation_id=conversation_id,
            question=req.question,
            rewritten_query=rewritten,
            answer=answer,
            refused=refused,
            skill_used=skill_name,
            skill_selection_reason=skill_reason,
            provider=provider,
            model=model,
            collection=effective_collection,
            citations=citations,
            retrieved_chunks=chunks,
            latency_ms=latency_ms,
            ttft_ms=ttft_ms,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            estimated_cost_usd=cost,
        )

    def ask_stream(self, req: AskRequest) -> Iterator[dict]:
        """Yield structured SSE events: meta -> token* -> done."""
        t_start = time.perf_counter()
        (
            trace_id,
            conversation_id,
            rewritten,
            effective_collection,
            skill,
            skill_reason,
            chunks,
            sys_prompt,
            user_prompt,
            refused,
            _,
            _,
        ) = self._prepare(req)
        skill_name = skill.name if skill else "default"

        yield {
            "event": "meta",
            "data": {
                "trace_id": trace_id,
                "conversation_id": conversation_id,
                "rewritten_query": rewritten,
                "collection": effective_collection,
                "skill_used": skill_name,
                "skill_selection_reason": skill_reason,
                "refused": refused,
                "provider": self.llm.active_provider,
                "model": self.llm.active_model,
            },
        }

        if refused:
            answer = self.settings.generation.refusal_message
            first_token_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
            for token in self.llm.stream_tokens(answer, chunk_words=3):
                yield {"event": "token", "data": {"delta": token}}
        else:
            pieces: List[str] = []
            first_token_ms = None
            for token in self.llm.generate_stream(req.question, sys_prompt, user_prompt, chunks, skill):
                if first_token_ms is None:
                    first_token_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
                pieces.append(token)
                yield {"event": "token", "data": {"delta": token}}
            answer = "".join(pieces)

        latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        ttft_ms = first_token_ms or latency_ms
        citations = [] if refused else extract_citations(answer, chunks)
        in_tokens = estimate_tokens(sys_prompt + "\n" + user_prompt) if not refused else estimate_tokens(req.question)
        out_tokens = estimate_tokens(answer)
        cost = self.settings.estimate_cost(self.llm.active_provider, in_tokens, out_tokens)

        self.db.add_message(conversation_id, "user", req.question)
        self.db.add_message(
            conversation_id,
            "assistant",
            answer,
            trace_id=trace_id,
            citations=[c.model_dump() for c in citations],
        )
        self.db.save_trace(
            {
                "trace_id": trace_id,
                "conversation_id": conversation_id,
                "question": req.question,
                "rewritten_query": rewritten,
                "collection": effective_collection,
                "skill_used": skill_name,
                "skill_reason": skill_reason,
                "mode": req.mode,
                "provider": self.llm.active_provider,
                "model": self.llm.active_model,
                "refused": refused,
                "retrieved_chunks": [
                    {
                        "chunk_id": c.chunk_id,
                        "citation": c.citation,
                        "section_heading": c.section_heading,
                        "dense_score": c.dense_score,
                        "bm25_score": c.bm25_score,
                        "rrf_score": c.rrf_score,
                        "rerank_score": c.rerank_score,
                        "final_score": c.final_score,
                    }
                    for c in chunks
                ],
                "prompt_preview": (sys_prompt + "\n\n" + user_prompt)[:1200],
                "answer": answer,
                "latency_ms": latency_ms,
                "ttft_ms": ttft_ms,
                "input_tokens": in_tokens,
                "output_tokens": out_tokens,
                "estimated_cost_usd": cost,
                "created_at": utc_now_iso(),
            }
        )

        yield {
            "event": "done",
            "data": {
                "trace_id": trace_id,
                "conversation_id": conversation_id,
                "answer": answer,
                "refused": refused,
                "citations": [c.model_dump() for c in citations],
                "retrieved_chunks": [c.model_dump() for c in chunks],
                "latency_ms": latency_ms,
                "ttft_ms": ttft_ms,
                "input_tokens": in_tokens,
                "output_tokens": out_tokens,
                "estimated_cost_usd": cost,
            },
        }
