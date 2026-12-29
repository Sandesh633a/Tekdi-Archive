# Tekdi Configurable RAG Assistant with Skills and MCP

A grounded, citation-backed Retrieval-Augmented Generation (RAG) assistant usable in **three ways**:
1. **Web Chat Interface** — streaming SSE answers, clickable `[source, p.X]` citations opening a chunk viewer, drag-and-drop multi-format document upload with live ingest progress, collection & skill selectors, thumbs up/down feedback, and observability traces.
2. **MCP Server (`stdio` + Streamable HTTP)** — exposes `search_documents`, `ask`, `list_collections`, `list_skills`, auth-protected `ingest_document`, skills as MCP **prompts**, and indexed documents as MCP **resources**.
3. **Hot-Reloaded Skills System** — `skills/<name>/SKILL.md` folders dynamically customize persona, system prompt, retrieval settings (`collection`, `top_k`, `filters`, `min_evidence_score`), and output format **without restarting** the server. Ships with 3 in-app skills plus the external `companion_skill/rag-mcp-assistant/SKILL.md`.

---

## Architecture

```mermaid
flowchart LR
    U[Web Chat UI] -->|POST /api/chat/stream SSE| API[FastAPI Server]
    C[Claude Desktop / Cursor / VS Code] -->|stdio or HTTP /mcp + Bearer Auth| MCP[MCP JSON-RPC Server]
    API --> RAG[RAGService]
    MCP --> RAG
    ING[IngestionPipeline<br/>PDF, DOCX, MD, HTML, TXT] --> DB[(SQLite + Vectors + Traces + Feedback)]
    RAG --> SK[SkillManager<br/>Hot-Reload SKILL.md]
    RAG --> RET[HybridRetriever<br/>Dense + BM25 + RRF + Rerank]
    RET --> DB
    RAG --> LLM[Swappable LLM<br/>Local Extractive / OpenAI / Anthropic / Gemini / Ollama]
    RAG --> DB
```

---

## Quick Start (One Command)

### Option A: Local Script (Windows PowerShell)
```powershell
.\start.ps1
```
*(Automatically checks Python 3.10+ & Node.js, creates `.env` from `.env.example` and a local `.venv`, installs backend & frontend dependencies, builds `frontend/dist`, seeds & evaluates the sample corpus, and launches FastAPI at `http://127.0.0.1:8000`.)*

If Windows blocks script execution, run:
```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

### Option B: Local Script (macOS / Linux)
```bash
cp .env.example .env
sh start.sh
```

### Option C: Docker Compose
```bash
docker compose up --build
```
- Web Chat UI: `http://127.0.0.1:8000` (serves the built React + Vite + Tailwind app from `frontend/dist`)
- Optional React Dev Server (hot reload): `cd frontend && npm run dev` (`http://127.0.0.1:5173`, proxied to `:8000`)
- Swagger / OpenAPI Docs: `http://127.0.0.1:8000/docs`
- Streamable HTTP MCP Endpoint: `http://127.0.0.1:8000/mcp` (and standalone on port `8001` via Docker Compose)

---

## Running Tests & Evaluation Harness

```bash
# Unit & integration tests (11/11 tests: chunking, PDF/DOCX/HTML parsing, incremental indexing, RRF, hot-reload skills, refusal, MCP, FastAPI)
python -m unittest discover -s tests -v
# or with pytest:
pytest -v

# One-command evaluation harness & ablation table
python sample_data/generate_sample_docs.py
python -m app.eval.run_eval
```

### Latest Verified Ablation Results (`sample_data/eval_questions.json`, 13 questions, `top_k=5`)

| Mode | Recall@K | MRR | Correctness | Faithfulness | Citation Acc | Refusal Rate | p50 (ms) | p95 (ms) | Avg Cost ($) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `dense` | 1.000 | 1.000 | 0.800 | 0.991 | 0.800 | 1.000 | 16.2 | 17.7 | 0.000000 |
| `hybrid` | 1.000 | 1.000 | 0.950 | 0.991 | 1.000 | 1.000 | 15.4 | 17.6 | 0.000000 |
| `hybrid_rerank` | 1.000 | 1.000 | 1.000 | 0.991 | 1.000 | 1.000 | 16.3 | 18.0 | 0.000000 |

---

## Configuration Reference

All settings live in `config.yaml`, with secrets and provider overrides read from `.env` (never committed):

| Setting | Default | Description |
|---|---|---|
| `ingestion.chunk_size` | `800` | Structure-aware chunk target size in characters (~180–200 tokens) |
| `ingestion.chunk_overlap` | `140` | Overlap (~17.5%) preserving cross-chunk context |
| `ingestion.preserve_tables` | `true` | Keeps Markdown/extracted tables intact up to `1800` chars |
| `retrieval.rrf_k` | `60` | Reciprocal Rank Fusion smoothing constant |
| `retrieval.dense_weight` / `bm25_weight` | `0.55 / 0.45` | Relative rank weights for hybrid fusion |
| `retrieval.embedding_provider` | `local_tfidf_hash` | `local_tfidf_hash`, `sentence_transformers`, `openai`, `ollama` |
| `retrieval.reranker_provider` | `hybrid_local` | `hybrid_local`, `cross_encoder` (`BAAI/bge-reranker-base`), or `cohere` |
| `retrieval.min_evidence_score` | `0.26` | Calibrated grounding refusal threshold |
| `generation.provider` | `local_extractive` | `local_extractive`, `openai`, `anthropic`, `gemini`, `ollama` |
| `MCP_AUTH_TOKEN` (`.env`) | `change-me-local-dev-token` | Bearer token guarding HTTP `/mcp` and `ingest_document` |

---

## MCP Client Configuration Snippets

### Claude Desktop (`claude_desktop_config.json`, stdio)
```json
{
  "mcpServers": {
    "tekdi-rag-mcp": {
      "command": "python",
      "args": ["-m", "app.mcp_server.server", "--transport", "stdio"],
      "cwd": "E:/Tekdi Courses/Demo Project",
      "env": {
        "MCP_AUTH_TOKEN": "change-me-local-dev-token"
      }
    }
  }
}
```

### Cursor (Streamable HTTP + Bearer Auth)
```json
{
  "mcpServers": {
    "tekdi-rag-mcp-http": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {
        "Authorization": "Bearer change-me-local-dev-token"
      }
    }
  }
}
```

### VS Code MCP (`.vscode/mcp.json`, stdio)
```json
{
  "servers": {
    "tekdi-rag-mcp": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "app.mcp_server.server", "--transport", "stdio"]
    }
  }
}
```

### MCP Inspector CLI
```bash
npx @modelcontextprotocol/inspector python -m app.mcp_server.server --transport stdio
```

---

## Skills Included

| Skill | Location | Purpose |
|---|---|---|
| `policy-qa` | `skills/policy-qa/SKILL.md` | Strict policy citations, numeric thresholds, refusal discipline |
| `tech-spec-explainer` | `skills/tech-spec-explainer/SKILL.md` | Architecture, API endpoints, parameter defaults, error handling |
| `executive-summariser` | `skills/executive-summariser/SKILL.md` | Bottom-line-up-front brief, KPIs, milestones, risks |
| `rag-mcp-assistant` (companion) | `companion_skill/rag-mcp-assistant/SKILL.md` | Guides external agents on `search_documents` vs `ask`, citations, and stopping rules |

---

## Mandatory Documentation

- [Document 1 — Solution Architecture & Technical Design](docs/01_solution_architecture_and_design.md)
- [Document 2 — AI Tools Utilization & Justification Report](docs/02_ai_tools_utilization_report.md)
- [Document 3 — Testing & Evaluation Report](docs/03_testing_and_evaluation_report.md)
- [API & MCP Documentation](docs/04_api_and_mcp_documentation.md)

---

## Known Limitations

- The default offline `local_tfidf_hash` embedder and `local_extractive` LLM enable zero-key reproducibility and ultra-low latency (~25 ms), but switching to `sentence_transformers` (`BAAI/bge-m3`), `cross_encoder` (`BAAI/bge-reranker-base`), and a hosted/Ollama LLM will improve paraphrased semantic recall on large corpora.
- Image-only scanned PDFs without embedded text require OCR or a vision model (listed as an optional stretch goal).
- Single-node SQLite vector scan is fast up to ~5,000–10,000 chunks (1,000+ pages); multi-tenant enterprise scale should migrate the vector layer to Qdrant or pgvector.
