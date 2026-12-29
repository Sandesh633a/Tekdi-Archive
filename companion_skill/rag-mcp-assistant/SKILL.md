---
name: rag-mcp-assistant
description: Teaches external AI agents (Claude Desktop, Cursor, VS Code, custom MCP clients) how to effectively call the Tekdi RAG MCP server tools (search_documents, ask, list_collections, list_skills, ingest_document), cite accurately, and refuse cleanly when evidence is missing.
---

# Companion Skill: Using the Tekdi RAG MCP Server

Follow these rules whenever you connect to the `tekdi-rag-mcp` server.

## 1. Discovery First

Before querying an unfamiliar workspace, call:
- `list_collections` — confirm exact collection names before filtering.
- `list_skills` — inspect available personas (`policy-qa`, `tech-spec-explainer`, `executive-summariser`, or user-added skills).

## 2. Choosing `search_documents` vs `ask`

| Situation | Tool to Call | Why |
|---|---|---|
| You want to inspect raw passages, verify exact numbers/tables, synthesize across multiple queries, or apply metadata filters (`source`, `date_from`, `date_to`). | `search_documents` | Returns ranked chunks with hybrid/rerank scores, metadata, and exact citations without compressing details. |
| You want a ready-made grounded answer formatted by a specific skill persona (`policy-qa`, `tech-spec-explainer`, `executive-summariser`). | `ask` | Runs hybrid retrieval + reranking + skill prompt + refusal gate in one step and returns inline citations. |
| You need to add/update a document (with valid bearer token configured). | `ingest_document` | Incrementally parses, chunks, embeds, and indexes a single document while skipping duplicates. |

## 3. Citation Rules

- Preserve exact `[source_file, p.N]` citations returned by `search_documents` or `ask`.
- Do NOT renumber pages, merge citations from different files, or cite facts not present in the returned chunk text.
- If quoting a table row or numeric limit, copy the value verbatim.

## 4. Stopping & Refusal Rule

- If `ask` returns `"Not found in the documents..."` OR `search_documents` returns empty chunks / low relevance scores (`< 0.16`):
  1. Retry **at most once** with a cleaner synonym or broader `collection` (if appropriate).
  2. If evidence is still missing, **STOP immediately** and tell the user the answer is not found in the indexed corpus.
  3. **NEVER** fall back to general world knowledge for internal policies, specs, or confidential numbers.

## 5. Error Handling

- On `401 / Unauthorized` from HTTP transport or `ingest_document`: inform the user to verify `MCP_AUTH_TOKEN`.
- On unknown `collection` or `skill`: re-run `list_collections` / `list_skills` and retry with a valid identifier.
