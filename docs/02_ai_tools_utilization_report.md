# Document 2: AI Tools Utilization and Justification Report

**Project:** Configurable RAG Assistant with Skills and MCP  
**Date:** 26 December 2026  

---

## Tool Utilization Log

| Tool | Purpose | Specific Development Activity & Why Needed | Used Directly or Modified | How Output Was Validated | Could Task Be Completed Without Tool? | What Was Learned |
|---|---|---|---|---|---|---|
| **Antigravity (Gemini)** | Architecture scaffolding, backend/UI code generation, test writing, documentation | Designed modular repository layout, implemented multi-format parsers (`PyMuPDF`, `python-docx`, `BeautifulSoup4`), structure-aware chunker, BM25 + dense RRF fusion, reranker, hot-reloaded `SKILL.md` manager, dual-transport MCP JSON-RPC server, FastAPI SSE endpoints, Web Chat UI, evaluation harness, and sample corpus generator. Needed to accelerate full-stack delivery cleanly within intern project constraints. | **Modified** — Initial reranker used within-pool max normalization, which caused `hybrid_rerank` to fail refusal checks (`refusal_rate = 0.000`). Diagnosed via eval output and modified to absolute bounded calibration (`bm25 / (bm25 + 4.0)`, `rrf / 0.01639`, and top-chunk coverage checks). Also removed an unused type annotation in `parse_pdf`. | Ran `python -m unittest discover -s tests -v` (8/8 passed), ran `python -m app.eval.run_eval` before and after calibration fix (verifying refusal rate rose from `0.000` to `1.000` while maintaining `1.000` correctness and citation accuracy), and tested MCP stdio transport directly via piped JSON-RPC subprocess. | Yes, with significantly more manual effort (10–15 working days). | Relative score normalization inside a candidate pool hides missing evidence when every retrieved chunk is weak; evaluating on unanswerable queries early exposes calibration bugs immediately. |

---

## Accountability Statement

Every module, algorithm, default parameter, schema, and trade-off in this repository is written in plain, readable Python without opaque framework wrappers, and can be explained, debugged, and live-edited directly:
- **Chunking:** `app/ingestion/chunker.py` (`chunk_size=800`, `chunk_overlap=140`, heading flush, table row splitting)
- **Hybrid Fusion:** `app/retrieval/hybrid.py` (Okapi BM25 + cosine similarity + weighted RRF `rrf_k=60`)
- **Reranking & Refusal Calibration:** `app/retrieval/reranker.py` & `app/generation/grounding.py`
- **Skills Hot Reload:** `app/skills/manager.py` (`mtime` snapshot diffing)
- **MCP Protocol & Auth:** `app/mcp_server/server.py` (JSON-RPC 2.0 `stdio` + HTTP Bearer auth)
