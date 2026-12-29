# API and MCP Documentation

**Base URL (REST + Web UI + Streamable HTTP MCP):** `http://127.0.0.1:8000`  
**Interactive OpenAPI / Swagger UI:** `http://127.0.0.1:8000/docs`  
**Standalone MCP HTTP Port (Docker Compose):** `http://127.0.0.1:8001/mcp`  

---

## 1. REST Endpoints

### `GET /api/health`
Returns server status, active providers, and counts.
```json
{
  "status": "ok",
  "app": "Tekdi Configurable RAG Assistant",
  "llm_provider": "local_extractive",
  "llm_model": "local-grounded-v1",
  "embedding_provider": "local_tfidf_hash",
  "reranker_provider": "hybrid_local",
  "collections_count": 4,
  "documents_count": 5,
  "skills_count": 3
}
```

### `POST /api/ingest` (Multipart Form)
Incrementally ingest or update a PDF, DOCX, MD, HTML, or TXT file. Skips exact byte duplicates via SHA-256 hash.
- Form fields: `file` (binary), `collection` (string, default `"default"`).
- **200 Response:**
```json
{
  "status": "indexed",
  "doc_id": "56816621f502af2f",
  "source_file": "hr_remote_policy.pdf",
  "collection": "policies",
  "chunk_count": 5,
  "page_count": 2,
  "message": "Successfully indexed 5 chunks across 2 page(s)."
}
```
- **400 Error:** Empty file or unsupported extension.

### `POST /api/ingest/stream` (SSE Progress)
Same inputs as `/api/ingest`, returning `text/event-stream` progress events (`uploading`, `hashing`, `parsing`, `chunking`, `embedding`, `indexing`, `done`).

### `POST /api/search`
Hybrid search without LLM generation.
- Request:
```json
{
  "query": "broadband reimbursement limit",
  "collection": "policies",
  "top_k": 5,
  "mode": "hybrid_rerank",
  "filters": { "source": "hr_remote_policy.pdf", "date_from": "2026-01-01" }
}
```
- **200 Response:** Ranked `results[]` with `chunk_id`, `citation`, `section_heading`, `dense_score`, `bm25_score`, `rrf_score`, `rerank_score`, `final_score`, and `content`.

### `POST /api/ask`
Synchronous grounded Q&A returning answer, inline citations, trace ID, latency, tokens, and estimated USD cost.
- Request:
```json
{
  "question": "What is the annual entitlement for Earned Leave?",
  "collection": "policies",
  "skill": "auto",
  "top_k": 5,
  "mode": "hybrid_rerank"
}
```
- **400 Error:** Unknown explicit skill name.

### `POST /api/chat/stream` (SSE Streaming)
Emits three event types:
1. `event: meta` — `{trace_id, conversation_id, rewritten_query, collection, skill_used, refused, provider, model}`
2. `event: token` — `{delta}` (streamed word chunks)
3. `event: done` — full `answer`, `citations[]`, `retrieved_chunks[]`, `ttft_ms`, `latency_ms`, `input_tokens`, `output_tokens`, `estimated_cost_usd`

### Additional Endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `/api/collections` | `GET`, `POST` | List or create named collections |
| `/api/collections/{name}` | `DELETE` | Delete non-default collection |
| `/api/documents` | `GET` | List indexed documents (optional `?collection=`) |
| `/api/documents/{doc_id}` | `DELETE` | Incrementally delete a document and its chunks |
| `/api/chunks/{chunk_id}` | `GET` | Retrieve full chunk content & metadata for citation drawer |
| `/api/skills` | `GET` | List hot-reloaded skills |
| `/api/skills/reload` | `POST` | Force reload `skills/*/SKILL.md` |
| `/api/feedback` | `GET`, `POST` | Save or inspect thumbs up/down feedback |
| `/api/feedback/export` | `GET` | Download feedback as JSON (optional `?rating=up|down`) |
| `/api/traces` | `GET` | Inspect recent query traces |
| `/api/traces/{trace_id}` | `GET` | Fetch full trace detail (chunks, scores, rewritten query, prompt preview) |
| `/api/eval/latest` | `GET` | Fetch latest `data/eval_results.json` ablation summary |
| `/api/mcp/snippets` | `GET` | Fetch copy-paste client snippets for Claude Desktop, Cursor, VS Code, MCP Inspector |
| `/mcp` | `GET`, `POST`, `DELETE` | Streamable HTTP MCP transport (health, JSON-RPC single/batch with Bearer auth, close) |

---

## 2. MCP Tools (`stdio` and Streamable HTTP `POST /mcp`)

HTTP requests require header `Authorization: Bearer <MCP_AUTH_TOKEN>`. Missing/invalid token returns **HTTP 401**.

| Tool Name | Input Schema | Returns | Auth Required |
|---|---|---|---|
| `search_documents` | `{ query: string (req), collection?: string, top_k?: int (1-20), filters?: { source?, date_from?, date_to? } }` | Ranked chunks with citations, metadata, and hybrid/rerank scores | HTTP transport token |
| `ask` | `{ question: string (req), collection?: string, skill?: string ("auto"), top_k?: int, filters?: object }` | Grounded answer, citations, `refused` flag, skill used, latency, cost | HTTP transport token |
| `list_collections` | `{}` | Collections with document and chunk counts | HTTP transport token |
| `list_skills` | `{}` | Active hot-reloaded skills with descriptions and retrieval overrides | HTTP transport token |
| `ingest_document` | `{ collection?: string, file_path?: string, filename?: string, content_base64?: string, auth_token?: string }` | `IngestResult` (`indexed` / `updated` / `skipped_duplicate`) | **Strictly enforced** (`auth_token` on stdio or Bearer header on HTTP) |

### Example MCP Request (`tools/call` → `ask`)
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "ask",
    "arguments": {
      "question": "What is the P1 acknowledgement SLA?",
      "collection": "policies",
      "skill": "policy-qa"
    }
  }
}
```

### Example MCP Error Response (`UNAUTHORIZED`)
```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "UNAUTHORIZED: ingest_document requires a valid MCP_AUTH_TOKEN (pass Authorization: Bearer <token> over HTTP or 'auth_token' argument over stdio)."
      }
    ],
    "isError": true
  }
}
```

### MCP Prompts & Resources
- **`prompts/list` / `prompts/get`:** Every skill folder under `skills/` is exposed as an MCP prompt accepting `question` (required) and `collection` (optional).
- **`resources/list` / `resources/read`:** Every indexed document is exposed at `rag://document/{doc_id}` returning its ordered chunk contents with page and section headings.
