"""MCP Server supporting both stdio and Streamable HTTP transports with Bearer token auth.

Implements Model Context Protocol (JSON-RPC 2.0) methods:
- initialize / ping
- tools/list, tools/call:
    * search_documents (query, collection, top_k, filters)
    * ask (question, collection, skill, top_k, filters)
    * list_collections ()
    * list_skills ()
    * ingest_document (file_path OR filename+content_base64, collection, auth_token) [auth required]
- prompts/list, prompts/get (all hot-reloaded SKILL.md folders exposed as MCP prompts)
- resources/list, resources/read (indexed documents exposed as rag://document/{doc_id})

Usage:
  python -m app.mcp_server.server --transport stdio
  python -m app.mcp_server.server --transport http --host 127.0.0.1 --port 8001
"""

from __future__ import annotations

import argparse
import base64
import hmac
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.container import AppContainer, build_container
from app.logging_utils import get_logger, log_event
from app.models import AskRequest, MetadataFilters

logger = get_logger("mcp_server")

MCP_PROTOCOL_VERSION = "2025-03-26"

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "search_documents",
        "description": (
            "Search the indexed document corpus using hybrid search (BM25 + dense embeddings + RRF + rerank). "
            "Returns ranked chunks with inline citations, section headings, and relevance scores. "
            "Prefer this when verifying exact numbers/tables or synthesizing across multiple queries."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string."},
                "collection": {"type": "string", "description": "Optional collection name to restrict search (omit or 'all' for all)."},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5, "description": "Number of chunks to return."},
                "filters": {
                    "type": "object",
                    "description": "Optional metadata filters.",
                    "properties": {
                        "source": {"type": "string", "description": "Substring match on source filename."},
                        "date_from": {"type": "string", "description": "Inclusive YYYY-MM-DD lower bound."},
                        "date_to": {"type": "string", "description": "Inclusive YYYY-MM-DD upper bound."},
                    },
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "ask",
        "description": (
            "Ask a question and receive a grounded, cited answer formatted using an optional skill persona "
            "(e.g. policy-qa, tech-spec-explainer, executive-summariser, or 'auto'). "
            "Explicitly responds 'Not found in the documents.' when evidence is missing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "Natural-language question to answer from indexed documents."},
                "collection": {"type": "string", "description": "Optional collection name."},
                "skill": {"type": "string", "default": "auto", "description": "Skill name ('policy-qa', 'tech-spec-explainer', 'executive-summariser', 'auto', or 'none')."},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "description": "Optional override for top_k chunks."},
                "filters": {
                    "type": "object",
                    "properties": {
                        "source": {"type": "string"},
                        "date_from": {"type": "string"},
                        "date_to": {"type": "string"},
                    },
                },
            },
            "required": ["question"],
        },
    },
    {
        "name": "list_collections",
        "description": "List all named document collections with document and chunk counts.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_skills",
        "description": "List all available SKILL.md personas (hot-reloaded) with descriptions and retrieval settings.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "ingest_document",
        "description": (
            "Incrementally ingest or update a single document (PDF, DOCX, MD, HTML, TXT) while skipping duplicates. "
            "Requires valid bearer token authentication (HTTP header Authorization: Bearer <token>, or auth_token argument on stdio)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {"type": "string", "default": "default", "description": "Target collection name."},
                "file_path": {"type": "string", "description": "Absolute local path to a document to ingest."},
                "filename": {"type": "string", "description": "Original filename when providing content_base64."},
                "content_base64": {"type": "string", "description": "Base64-encoded document bytes."},
                "auth_token": {"type": "string", "description": "Auth token (required when not authenticated via HTTP Bearer header)."},
            },
            "required": [],
        },
    },
]


def verify_bearer_token(expected: str, provided: Optional[str]) -> bool:
    if not expected:
        return True
    if not provided:
        return False
    token = provided.strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    return hmac.compare_digest(expected, token)


class RAGMCPServer:
    """Core MCP handler reusable by stdio loop, FastAPI /mcp endpoint, standalone HTTP server, and tests."""

    def __init__(self, container: AppContainer):
        self.container = container

    def call_tool(self, name: str, arguments: Dict[str, Any], authenticated: bool = False) -> Dict[str, Any]:
        try:
            if name == "list_collections":
                cols = self.container.db.list_collections()
                return self._tool_ok({"collections": cols})

            if name == "list_skills":
                skills = [
                    {
                        "name": s.name,
                        "description": s.description,
                        "retrieval": s.retrieval,
                        "references": s.references,
                        "keywords": s.keywords,
                    }
                    for s in self.container.skills.list_skills()
                ]
                return self._tool_ok({"skills": skills})

            if name == "search_documents":
                query = str(arguments.get("query") or "").strip()
                if not query:
                    return self._tool_error("INVALID_ARGUMENT: 'query' must be a non-empty string.")
                collection = arguments.get("collection")
                top_k = int(arguments.get("top_k") or self.container.settings.retrieval.default_top_k)
                raw_filters = arguments.get("filters") or {}
                filters = MetadataFilters(
                    collection=collection,
                    source=raw_filters.get("source"),
                    date_from=raw_filters.get("date_from"),
                    date_to=raw_filters.get("date_to"),
                )
                chunks = self.container.retriever.search(
                    query=query,
                    collection=collection,
                    top_k=max(1, min(20, top_k)),
                    filters=filters,
                    mode="hybrid_rerank",
                )
                return self._tool_ok(
                    {
                        "query": query,
                        "collection": collection or "all",
                        "count": len(chunks),
                        "results": [
                            {
                                "chunk_id": c.chunk_id,
                                "citation": c.citation,
                                "source_file": c.source_file,
                                "page": c.page,
                                "section_heading": c.section_heading,
                                "collection": c.collection,
                                "ingest_date": c.ingest_date,
                                "scores": {
                                    "dense": c.dense_score,
                                    "bm25": c.bm25_score,
                                    "rrf": c.rrf_score,
                                    "rerank": c.rerank_score,
                                    "final": c.final_score,
                                },
                                "content": c.content,
                            }
                            for c in chunks
                        ],
                    }
                )

            if name == "ask":
                question = str(arguments.get("question") or "").strip()
                if not question:
                    return self._tool_error("INVALID_ARGUMENT: 'question' must be a non-empty string.")
                raw_filters = arguments.get("filters") or {}
                req = AskRequest(
                    question=question,
                    collection=arguments.get("collection"),
                    skill=arguments.get("skill") or "auto",
                    top_k=arguments.get("top_k"),
                    filters=MetadataFilters(
                        collection=arguments.get("collection"),
                        source=raw_filters.get("source"),
                        date_from=raw_filters.get("date_from"),
                        date_to=raw_filters.get("date_to"),
                    ),
                )
                res = self.container.rag.ask(req, persist_chat=False)
                return self._tool_ok(
                    {
                        "trace_id": res.trace_id,
                        "answer": res.answer,
                        "refused": res.refused,
                        "skill_used": res.skill_used,
                        "skill_selection_reason": res.skill_selection_reason,
                        "collection": res.collection,
                        "citations": [c.model_dump() for c in res.citations],
                        "latency_ms": res.latency_ms,
                        "estimated_cost_usd": res.estimated_cost_usd,
                    }
                )

            if name == "ingest_document":
                if self.container.settings.mcp.require_auth and not authenticated:
                    token_arg = arguments.get("auth_token")
                    if not verify_bearer_token(self.container.settings.mcp_auth_token, token_arg):
                        return self._tool_error(
                            "UNAUTHORIZED: ingest_document requires a valid MCP_AUTH_TOKEN "
                            "(pass Authorization: Bearer <token> over HTTP or 'auth_token' argument over stdio)."
                        )
                collection = arguments.get("collection") or self.container.settings.retrieval.default_collection
                file_path_str = arguments.get("file_path")
                content_b64 = arguments.get("content_base64")
                filename = arguments.get("filename")

                if file_path_str:
                    res = self.container.ingestion.ingest_file(Path(file_path_str), collection=collection)
                    return self._tool_ok(res.model_dump()) if res.status != "error" else self._tool_error(res.message)
                if content_b64 and filename:
                    raw_bytes = base64.b64decode(content_b64)
                    if len(raw_bytes) > 25 * 1024 * 1024:
                        return self._tool_error("PAYLOAD_TOO_LARGE: Document exceeds 25 MB limit.")
                    res = self.container.ingestion.ingest_bytes(raw_bytes, filename=filename, collection=collection)
                    return self._tool_ok(res.model_dump()) if res.status != "error" else self._tool_error(res.message)
                return self._tool_error(
                    "INVALID_ARGUMENT: Provide either 'file_path' or both 'filename' and 'content_base64'."
                )

            return self._tool_error(f"UNKNOWN_TOOL: Tool '{name}' does not exist. Available: {[t['name'] for t in TOOL_DEFINITIONS]}")
        except ValueError as ve:
            return self._tool_error(f"VALIDATION_ERROR: {ve}")
        except Exception as exc:
            log_event(logger, "MCP tool error", tool=name, error=str(exc))
            return self._tool_error(f"INTERNAL_ERROR: {exc}")

    def list_prompts(self) -> List[Dict[str, Any]]:
        prompts = []
        for s in self.container.skills.list_skills():
            prompts.append(
                {
                    "name": s.name,
                    "description": s.description,
                    "arguments": [
                        {"name": "question", "description": "User question to answer using this skill.", "required": True},
                        {"name": "collection", "description": "Optional collection name.", "required": False},
                    ],
                }
            )
        return prompts

    def get_prompt(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        skill = self.container.skills.get_skill(name)
        if not skill:
            raise ValueError(f"Unknown prompt/skill '{name}'")
        args = arguments or {}
        question = args.get("question", "<your question>")
        collection = args.get("collection", self.container.settings.retrieval.default_collection)
        text = (
            f"{skill.system_prompt}\n\n"
            f"{skill.output_format}\n\n"
            f"Instructions:\n{skill.instructions}\n\n"
            f"Apply this skill to answer in collection '{collection}': {question}"
        ).strip()
        return {
            "description": skill.description,
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        }

    def list_resources(self) -> List[Dict[str, Any]]:
        docs = self.container.db.list_documents()
        return [
            {
                "uri": f"rag://document/{d['doc_id']}",
                "name": d["source_file"],
                "description": f"Collection '{d['collection']}' · {d['page_count']} page(s) · {d['chunk_count']} chunk(s)",
                "mimeType": "text/plain",
            }
            for d in docs
        ]

    def read_resource(self, uri: str) -> Dict[str, Any]:
        prefix = "rag://document/"
        if not uri.startswith(prefix):
            raise ValueError(f"Unsupported resource URI '{uri}'. Expected format: rag://document/<doc_id>")
        doc_id = uri[len(prefix) :].strip()
        matching = self.container.db.get_chunks_by_doc_id(doc_id)
        if not matching:
            raise ValueError(f"Document resource '{doc_id}' not found.")
        body = "\n\n---\n\n".join(
            f"[Page {c['page']} · {c['section_heading']}]\n{c['content']}" for c in matching
        )
        return {"contents": [{"uri": uri, "mimeType": "text/plain", "text": body}]}

    def handle_jsonrpc_payload(self, payload: Any, authenticated: bool = False) -> Any:
        """Handle either a single JSON-RPC request object or a batch array."""
        if isinstance(payload, list):
            responses = [self.handle_jsonrpc(item, authenticated=authenticated) for item in payload]
            non_null = [r for r in responses if r is not None]
            return non_null if non_null else None
        return self.handle_jsonrpc(payload, authenticated=authenticated)

    def handle_jsonrpc(self, request: Dict[str, Any], authenticated: bool = False) -> Optional[Dict[str, Any]]:
        """Process a single MCP JSON-RPC 2.0 request object."""
        method = request.get("method", "")
        req_id = request.get("id")
        params = request.get("params") or {}

        # Notifications do not receive a response
        if method.startswith("notifications/") or req_id is None:
            return None

        try:
            if method == "initialize":
                return self._rpc_result(
                    req_id,
                    {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {
                            "tools": {"listChanged": False},
                            "prompts": {"listChanged": True},
                            "resources": {"listChanged": False},
                        },
                        "serverInfo": {
                            "name": self.container.settings.mcp.server_name,
                            "version": "1.0.0",
                        },
                    },
                )
            if method == "ping":
                return self._rpc_result(req_id, {})
            if method == "tools/list":
                return self._rpc_result(req_id, {"tools": TOOL_DEFINITIONS})
            if method == "tools/call":
                res = self.call_tool(
                    name=params.get("name", ""),
                    arguments=params.get("arguments") or {},
                    authenticated=authenticated,
                )
                return self._rpc_result(req_id, res)
            if method == "prompts/list":
                return self._rpc_result(req_id, {"prompts": self.list_prompts()})
            if method == "prompts/get":
                res = self.get_prompt(params.get("name", ""), params.get("arguments"))
                return self._rpc_result(req_id, res)
            if method == "resources/list":
                return self._rpc_result(req_id, {"resources": self.list_resources()})
            if method == "resources/read":
                res = self.read_resource(params.get("uri", ""))
                return self._rpc_result(req_id, res)
            return self._rpc_error(req_id, -32601, f"Method not found: {method}")
        except ValueError as ve:
            return self._rpc_error(req_id, -32602, str(ve))
        except Exception as exc:
            return self._rpc_error(req_id, -32603, f"Internal server error: {exc}")

    @staticmethod
    def _tool_ok(payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
            "structuredContent": payload,
            "isError": False,
        }

    @staticmethod
    def _tool_error(message: str) -> Dict[str, Any]:
        return {
            "content": [{"type": "text", "text": message}],
            "isError": True,
        }

    @staticmethod
    def _rpc_result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _rpc_error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def run_stdio_server(server: RAGMCPServer) -> None:
    """Line-delimited JSON-RPC stdio loop compatible with Claude Desktop, Cursor, VS Code, MCP Inspector."""
    log_event(logger, "Starting MCP stdio server", server_name=server.container.settings.mcp.server_name)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = server.handle_jsonrpc(req, authenticated=False)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def run_http_server(server: RAGMCPServer, host: str, port: int) -> None:
    """Standalone Streamable HTTP MCP server with Bearer token auth."""
    import uvicorn
    from fastapi import FastAPI, Header, HTTPException, Request
    from fastapi.responses import JSONResponse

    app = FastAPI(title="Tekdi RAG MCP Server (Streamable HTTP)", version="1.0.0")
    mcp_path = server.container.settings.mcp.http_path

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "server": server.container.settings.mcp.server_name, "transport": "streamable-http"}

    @app.get(mcp_path)
    def handle_mcp_get():
        return {"status": "ok", "transport": "streamable-http", "server": server.container.settings.mcp.server_name}

    @app.delete(mcp_path)
    def handle_mcp_delete():
        return JSONResponse(status_code=200, content={"closed": True})

    @app.post(mcp_path)
    async def handle_mcp(request: Request, authorization: Optional[str] = Header(default=None)):
        if server.container.settings.mcp.require_auth:
            if not verify_bearer_token(server.container.settings.mcp_auth_token, authorization):
                raise HTTPException(status_code=401, detail="Invalid or missing Bearer token for MCP HTTP transport.")
        body = await request.json()
        resp = server.handle_jsonrpc_payload(body, authenticated=True)
        if resp is None:
            return JSONResponse(status_code=202, content={"status": "accepted"})
        return JSONResponse(content=resp)

    if server.container.settings.mcp_auth_token == "change-me-local-dev-token":
        log_event(logger, "WARNING: Using default dev MCP_AUTH_TOKEN; override via .env in production.")
    log_event(logger, "Starting MCP Streamable HTTP server", host=host, port=port, path=mcp_path)
    uvicorn.run(app, host=host, port=port, log_level="warning")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tekdi Configurable RAG MCP Server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    container = build_container()
    mcp_server = RAGMCPServer(container)
    if args.transport == "stdio":
        run_stdio_server(mcp_server)
    else:
        run_http_server(mcp_server, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
