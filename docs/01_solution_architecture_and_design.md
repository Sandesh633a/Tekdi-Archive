# Document 1: Solution Architecture and Technical Design Document

**Project:** Configurable RAG Assistant with Skills and MCP  
**Version:** 1.0.0  
**Date:** 28 December 2026  

---

## 1. Introduction

### 1.1 Project Overview
The Configurable RAG Assistant is an end-to-end Retrieval-Augmented Generation system that ingests internal multi-format documents (PDF, DOCX, Markdown, HTML, TXT), indexes them incrementally into named collections, and answers questions strictly from retrieved evidence with inline `[source_file, p.N]` citations. When evidence is missing, it explicitly refuses (`"Not found in the documents."`).

### 1.2 Problem Statement
Teams keep internal policies, engineering specifications, wikis, and roadmaps scattered across heterogeneous files. Manual searching wastes time, and generic LLM chatbots hallucinate company-specific limits, SLAs, or exceptions.

### 1.3 Proposed Solution
A single modular Python backend powers three user-facing surfaces:
1. **Web Chat Interface** — streaming SSE answers, clickable inline citations opening source chunks, live upload progress, collection/skill selectors, feedback capture, and trace viewer.
2. **MCP Server (`stdio` and Streamable HTTP)** — standardized JSON-RPC 2.0 server exposing RAG tools, skills as MCP prompts, and documents as MCP resources.
3. **Hot-Reloaded Skills System** — portable `SKILL.md` folders controlling persona, prompt instructions, retrieval overrides, and output formatting without code changes or restarts.

### 1.4 Scope and Limitations
- **In Scope:** Multi-format parsing with table extraction, structure-aware chunking, incremental indexing & dedup, hybrid BM25 + dense RRF + reranking, query rewriting, grounded streaming generation, swappable LLM/embedding providers, skills hot reload & auto-selection, MCP stdio + HTTP with Bearer token auth, companion agent skill, evaluation harness, Docker setup, unit tests.
- **Limitations:** Scanned image-only PDFs lack OCR in v1; default local embedder/LLM optimizes for offline determinism rather than cross-lingual paraphrasing; SQLite vector scan targets single-node corpora (1,000+ pages).

---

## 2. Requirement Analysis

### 2.1 Functional Requirements Mapping
| Area | Requirement | Implementation |
|---|---|---|
| Ingestion | PDF, DOCX, MD, HTML, TXT + table extraction | `app/ingestion/parsers.py` (PyMuPDF, python-docx, BeautifulSoup4) |
| Ingestion | Structure-aware chunking + metadata | `app/ingestion/chunker.py` (`source_file`, `page`, `section_heading`, `collection`, `ingest_date`) |
| Ingestion | Incremental add/update/delete, skip duplicates | `app/ingestion/pipeline.py` (SHA-256 content hash + atomic SQLite upsert) |
| Retrieval | Hybrid BM25 + dense + RRF + rerank + filters + query rewrite | `app/retrieval/hybrid.py`, `bm25.py`, `embeddings.py`, `reranker.py`, `query_rewriter.py` |
| Generation | Grounded inline citations, refusal gate, streaming, swappable LLM | `app/generation/grounding.py`, `llm.py`, `service.py` |
| Chat UI | Streaming, clickable citations, upload progress, selectors, feedback | `frontend/` (React 19 + Vite 8 + Tailwind CSS v4) |
| Skills | `SKILL.md` frontmatter, overrides, auto-select, hot reload, 3 shipped skills | `app/skills/manager.py`, `skills/{policy-qa,tech-spec-explainer,executive-summariser}/` |
| MCP | 5 tools (auth on `ingest_document`), prompts, resources, stdio + HTTP | `app/mcp_server/server.py`, mounted also at `/mcp` |
| Companion | External agent usage guide | `companion_skill/rag-mcp-assistant/SKILL.md` |
| Evaluation | Recall@K, MRR, correctness, faithfulness, citation acc, refusal, latency, cost, ablation | `app/eval/run_eval.py` |

### 2.2 Non-Functional Requirements
- **Setup:** One command via `start.ps1`, `start.sh`, or `docker compose up --build`.
- **Configuration:** All tunables in `config.yaml`; secrets (`OPENAI_API_KEY`, `MCP_AUTH_TOKEN`, etc.) strictly via `.env`.
- **Scale:** SQLite WAL + NumPy vectorized dot products easily index and query 1,000+ pages locally.
- **Latency:** Target TTFT < 2 s, p95 < 8 s. Achieved in local eval: **p50 16.3 ms, p95 18.0 ms** (vectorized NumPy dot product + cached BM25 index invalidated cross-process via SQLite version signature).
- **Observability:** Single-line structured JSON logs + `query_traces` table capturing retrieved chunks, scores, prompt preview, token counts, latency, and cost per query.

### 2.3 Major Workflows
1. **Ingest:** Upload/file → SHA-256 dedup check → parse blocks & tables → structure-aware chunking → embed vectors → atomic SQLite upsert.
2. **Ask (Chat / REST / MCP):** Question → skill selection (explicit or auto) → follow-up query rewriting → metadata-filtered hybrid retrieval → RRF fusion → reranking → calibrated refusal gate → grounded generation + inline citations → SSE stream + trace persistence.
3. **MCP Call:** External client sends JSON-RPC 2.0 request over `stdio` or authenticated HTTP `/mcp` → `RAGMCPServer` validates schema/auth → delegates to shared `RAGService` / `HybridRetriever` / `SkillManager`.
4. **Skill Load (Hot Reload):** Before listing or selecting skills, `SkillManager.reload_if_changed()` compares `SKILL.md` `mtime` snapshots and reloads modified/new folders atomically with zero downtime.

---

## 3. Technology Stack & Justification

| Layer | Chosen Technology | Justification |
|---|---|---|
| Language | Python 3.10+ | First-class ecosystem for parsing, retrieval, MCP, and ML |
| Backend | FastAPI + Uvicorn | Async SSE streaming, automatic Swagger/OpenAPI schemas, Pydantic validation |
| Parsing | `PyMuPDF` (`pymupdf`) / `pypdf`, `python-docx`, `BeautifulSoup4` | Accurate layout/table extraction in true reading order across all 5 required file formats |
| Orchestration | Plain Python (`RAGService`) | Transparent, debuggable, zero hidden framework magic during live review |
| Persistence & Vectors | SQLite (WAL mode) + NumPy `float32` BLOBs | Atomic incremental updates, zero external server required for clean-machine setup; clean interface to swap Qdrant/pgvector later |
| Keyword Search | Pure-Python Okapi BM25 | Exact standard formula, transparent scoring, zero extra dependency; `rank-bm25` listed in `requirements.txt` |
| Embeddings | Pluggable (`local_tfidf_hash`, `sentence_transformers` `BAAI/bge-m3`, OpenAI, Ollama) | Zero-key offline determinism by default; drop-in dense semantic upgrade via config |
| Reranker | Pluggable (`hybrid_local`, `cross_encoder` `BAAI/bge-reranker-base`, `cohere`) | Absolute bounded calibration preventing noise inflation; drop-in cross-encoder or Cohere API |
| LLM | Swappable (`local_extractive`, OpenAI, Anthropic, Gemini, Ollama) | Satisfies hosted + local requirement and zero-secret reproducibility |
| MCP Server | Standards-compliant JSON-RPC 2.0 (`stdio` + Streamable HTTP) | Works identically in Claude Desktop, Cursor, VS Code, MCP Inspector, and offline sandboxes |
| Frontend | React 19 + Vite 8 + Tailwind CSS v4 (`frontend/`) | Clean component architecture, responsive design, fast HMR dev server, production build served by FastAPI |

---

## 4. System Architecture

### 4.1 High-Level Component Diagram
```mermaid
flowchart TB
    subgraph Clients
      WEB[Web Chat UI]
      EXT[Claude Desktop / Cursor / VS Code / MCP Inspector]
    end

    subgraph Server["FastAPI + MCP Runtime"]
      API[REST & SSE Endpoints]
      MCP[MCP JSON-RPC Handler<br/>stdio + HTTP /mcp]
      RAG[RAGService]
      SK[SkillManager<br/>Hot Reload]
      ING[IngestionPipeline]
      RET[HybridRetriever]
      LLM[LLMClient]
    end

    subgraph Storage
      SQL[(SQLite DB<br/>collections, docs, chunks,<br/>vectors, chats, traces, feedback)]
      FS[(skills/*/SKILL.md)]
    end

    WEB --> API
    EXT --> MCP
    API --> RAG
    API --> ING
    MCP --> RAG
    MCP --> ING
    RAG --> SK
    RAG --> RET
    RAG --> LLM
    SK --> FS
    ING --> SQL
    RET --> SQL
    RAG --> SQL
```

### 4.2 Query Data-Flow Diagram
```mermaid
sequenceDiagram
    participant U as User / MCP Client
    participant S as RAGService
    participant K as SkillManager
    participant Q as QueryRewriter
    participant R as HybridRetriever
    participant G as Grounding Gate & LLM
    participant D as SQLite

    U->>S: AskRequest(question, collection, skill, history)
    S->>K: select_skill(question, skill) [hot reload check]
    K-->>S: SkillInfo + retrieval overrides
    S->>Q: rewrite_query(question, history)
    Q-->>S: rewritten query
    S->>R: search(dense + BM25 → RRF → rerank)
    R->>D: filtered chunk + vector fetch
    D-->>R: chunks[]
    R-->>S: ranked top_k RetrievedChunk[]
    S->>G: should_refuse(scores, coverage)
    alt Missing Evidence
      G-->>S: refused=True ("Not found in the documents.")
    else Grounded Evidence
      G-->>S: grounded answer + inline [file, p.N] citations
    end
    S->>D: save trace + chat messages
    S-->>U: streamed tokens / AskResponse
```

---

## 5. RAG Architecture

### 5.1 Parsing and Chunking Strategy
- **Parsers:** PDF extracts tables via `page.find_tables()` as Markdown, skips image blocks, excludes table bounding boxes from prose extraction, and sorts text + table blocks together by `(y0, x0)` for true reading order. DOCX walks `body.iterchildren()` preserving exact heading/paragraph/table order. HTML converts `<table>` nodes to Markdown and strips `<script>`, `<style>`, `<nav>`, `<footer>`.
- **Chosen Defaults Justification:**
  - `chunk_size = 800` chars (~180–200 tokens): keeps one policy rule, table, or parameter block focused without topic dilution.
  - `chunk_overlap = 140` chars (~17.5%): retains boundary context across split prose without inflating top-k near-duplicates.
  - `respect_headings = true`: flushes buffer on heading changes so `section_heading` metadata stays accurate and prepends `[Heading]` context to chunks.
  - `preserve_tables = true` (`max_table_chars = 1800`): prevents splitting table headers from numeric rows; oversized tables repeat headers across row-bounded parts.

### 5.2 Embeddings, Hybrid Retrieval, Fusion, and Reranking
- **Dense:** Default `LocalFeatureHashEmbedder` projects unigrams (sublinear TF), word bigrams, and char 3-grams into a signed normalized 384-dim `float32` vector. Config switches seamlessly to `BAAI/bge-m3`, OpenAI, or Ollama.
- **BM25:** Standard Okapi BM25 (`k1=1.5`, `b=0.75`) excels on exact codes, SLAs, INR values, and endpoint paths.
- **RRF Fusion:** `score(d) = 0.55/(60 + rank_dense) + 0.45/(60 + rank_bm25)` merges ranked pools robustly across incompatible score scales.
- **Reranking:** `HybridLocalReranker` scores each candidate using **absolute bounded** signals (query token coverage, heading coverage, bigram proximity, exact phrase, numeric match, saturating BM25 curve `s/(s+4)`, and RRF ratio) rather than fragile within-pool max normalization. Optional `CrossEncoderReranker` (`BAAI/bge-reranker-base`) is supported via config.

### 5.3 Prompt Structure, Grounding, and Refusal Safeguards
- Base system prompt mandates answering strictly from retrieved chunks with `[source_file, p.N]` citations and explicit refusal.
- Active skill injects its `system_prompt` and `output_format`.
- Hard refusal gate (`should_refuse`) blocks generation whenever `rerank_score < min_evidence_score` (default `0.26`) OR lexical coverage is weak (`top_overlap < 0.40` and `global_overlap < 0.48`), stopping hallucinations before the LLM runs.

### 5.4 Evaluation Methodology
- `python -m app.eval.run_eval` runs answerable and unanswerable questions in three modes (`dense`, `hybrid`, `hybrid_rerank`), computing Recall@K, MRR, correctness, faithfulness, citation accuracy, refusal rate, latency p50/p95, and cost per query.

---

## 6. MCP and Skills Design

### 6.1 MCP Surface
- **Tools:** `search_documents`, `ask`, `list_collections`, `list_skills`, `ingest_document` (Bearer-token protected).
- **Prompts:** Every loaded `SKILL.md` folder is exposed via `prompts/list` and `prompts/get`.
- **Resources:** Every indexed document is exposed as `rag://document/{doc_id}`.
- **Transports & Auth:** Both `--transport stdio` and Streamable HTTP (`POST /mcp`) requiring `Authorization: Bearer <MCP_AUTH_TOKEN>`.

### 6.2 Skills Format, Selection, and Hot Reload
- Folder structure: `skills/<skill_name>/SKILL.md` (YAML frontmatter + Markdown instructions) + optional `references/`.
- Frontmatter supports `name`, `description`, `system_prompt`, `output_format`, `retrieval` (`collection`, `top_k`, `min_evidence_score`, `filters`), and `keywords`.
- Selection: explicit user choice overrides; `auto` scores question tokens/keywords against skill descriptions and activates the top match above `auto_select_threshold` (`0.14`).
- Hot reload: `mtime` snapshot check reloads added or edited skills automatically with zero server restart.
- Companion skill (`companion_skill/rag-mcp-assistant/SKILL.md`): teaches external agents discovery-first usage, `search_documents` vs `ask` selection, verbatim citations, and stopping rules.

---

## 7. Backend Architecture

- `app/config.py` — Pydantic config loaded from `config.yaml` + `.env`.
- `app/db.py` — thread-safe SQLite repository with WAL mode, cascading deletes on `documents` → `chunks`, `query_traces`, `feedback`, and `conversations`/`messages`.
- `app/container.py` — dependency injection container shared across REST, MCP, and Eval.
- `app/api/main.py` — FastAPI routes, SSE generators (`/api/chat/stream`, `/api/ingest/stream`), OpenAPI docs, static Web UI serving, and `/mcp` HTTP endpoint.
- **Error Handling:** Returns HTTP `400` (unsupported format / validation / unknown skill), `401` (invalid MCP bearer token), `404` (missing doc/collection/chunk); MCP tools return structured `isError: true` messages with actionable codes (`INVALID_ARGUMENT`, `UNAUTHORIZED`, `VALIDATION_ERROR`, `UNKNOWN_TOOL`).

---

## 8. Frontend Architecture

Single-page responsive React 19 + Vite 8 + Tailwind CSS v4 app in `frontend/src/` (`App.jsx`, `api.js`, `components/{ChatView,DocumentsView,SkillsView,ObservabilityView,McpEvalView,MarkdownAnswer,SlideDrawer,Toast,Icons}.jsx`) organized into 5 tabs:
1. **Chat & Citations** — SSE streaming bubble renderer, clickable `[source, p.X]` pills opening a slide-over source chunk drawer with dense/BM25/RRF/rerank score badges, thumbs up/down buttons.
2. **Documents & Upload** — drag-and-drop multi-format uploader streaming real-time ingest stages (`uploading → hashing → parsing → chunking → embedding → indexing → done`), collection management, delete controls.
3. **Skills (Hot Reload)** — card view of active `SKILL.md` configs + manual reload button.
4. **Traces & Feedback** — feedback KPI summary, query traces table (skill, mode, refusal, latency, tokens, cost), stored feedback list.
5. **MCP Config & Eval** — live ablation table from `data/eval_results.json` + copy-ready Claude Desktop, Cursor, VS Code, and MCP Inspector configs.

---

## 9. Deployment and Execution

- **One-command local:** `.\start.ps1` (Windows) or `sh start.sh` (Linux/macOS).
- **Docker Compose:** `docker compose up --build` starts `rag-api` (`:8000`) and standalone `rag-mcp-http` (`:8001`) with mounted `./data` and `./skills` volumes so skill hot-reload works inside containers.
- **Environment Variables:** `LLM_PROVIDER`, `LLM_MODEL`, `EMBEDDING_PROVIDER`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `COHERE_API_KEY`, `OLLAMA_BASE_URL`, `MCP_AUTH_TOKEN`, `RAG_CONFIG_PATH`.

---

## 10. Future Improvements

- Upgrade default offline embeddings to `BAAI/bge-m3` and reranker to `BAAI/bge-reranker-base` (already wired via `config.yaml`).
- Add OCR / vision-model extraction for scanned PDFs and embedded charts.
- Swap SQLite BLOB vector scan to Qdrant or pgvector for 50,000+ page multi-tenant deployments.
- Add optional in-app MCP client (Requirement I) and semantic query caching.
- Promote thumbs-down feedback rows into a human-reviewed regression evaluation suite.
