"""FastAPI entry point for Tekdi Configurable RAG Assistant."""

from __future__ import annotations

import json
import queue
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, get_settings
from app.container import AppContainer, build_container
from app.ingestion.parsers import SUPPORTED_EXTENSIONS
from app.mcp_server.server import RAGMCPServer, TOOL_DEFINITIONS, verify_bearer_token
from app.models import (
    AskRequest,
    AskResponse,
    CollectionCreateRequest,
    FeedbackRequest,
    SearchRequest,
)


def create_app(container: Optional[AppContainer] = None) -> FastAPI:
    ctr = container or build_container(get_settings())
    mcp_handler = RAGMCPServer(ctr)

    app = FastAPI(
        title=ctr.settings.app.name,
        version="1.0.0",
        description=(
            "Configurable RAG Assistant with hybrid retrieval (BM25 + Dense + RRF + Rerank), "
            "hot-reloaded SKILL.md personas, streaming grounded citations, evaluation harness, and MCP server."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.container = ctr
    app.state.mcp = mcp_handler

    # --- Health & Config Summary ---
    @app.get("/api/health", tags=["System"])
    def health() -> Dict[str, Any]:
        cols = ctr.db.list_collections()
        docs = ctr.db.list_documents()
        skills = ctr.skills.list_skills()
        return {
            "status": "ok",
            "app": ctr.settings.app.name,
            "llm_provider": ctr.llm.active_provider,
            "llm_configured_provider": ctr.llm.configured_provider,
            "llm_model": ctr.llm.active_model,
            "embedding_provider": ctr.settings.retrieval.embedding_provider,
            "reranker_provider": ctr.settings.retrieval.reranker_provider,
            "collections_count": len(cols),
            "documents_count": len(docs),
            "skills_count": len(skills),
        }

    @app.get("/api/config/summary", tags=["System"])
    def config_summary() -> Dict[str, Any]:
        return {
            "ingestion": ctr.settings.ingestion.model_dump(),
            "retrieval": ctr.settings.retrieval.model_dump(),
            "generation": {
                "provider": ctr.llm.active_provider,
                "model": ctr.llm.active_model,
                "temperature": ctr.settings.generation.temperature,
                "max_tokens": ctr.settings.generation.max_tokens,
            },
            "mcp": {
                "server_name": ctr.settings.mcp.server_name,
                "http_path": ctr.settings.mcp.http_path,
                "require_auth": ctr.settings.mcp.require_auth,
                "tools": [t["name"] for t in TOOL_DEFINITIONS],
            },
            "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
        }

    # --- Collections ---
    @app.get("/api/collections", tags=["Collections"])
    def list_collections() -> Dict[str, Any]:
        return {"collections": ctr.db.list_collections()}

    @app.post("/api/collections", tags=["Collections"])
    def create_collection(req: CollectionCreateRequest) -> Dict[str, Any]:
        name = req.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Collection name cannot be empty.")
        return {"collection": ctr.db.ensure_collection(name, req.description or "")}

    @app.delete("/api/collections/{name}", tags=["Collections"])
    def delete_collection(name: str) -> Dict[str, Any]:
        if name == "default":
            raise HTTPException(status_code=400, detail="Cannot delete the default collection.")
        if not ctr.db.delete_collection(name):
            raise HTTPException(status_code=404, detail=f"Collection '{name}' not found.")
        return {"deleted": True, "name": name}

    # --- Documents & Incremental Ingestion ---
    @app.get("/api/documents", tags=["Ingestion"])
    def list_documents(collection: Optional[str] = Query(default=None)) -> Dict[str, Any]:
        return {"documents": ctr.db.list_documents(collection=collection)}

    @app.post("/api/ingest", tags=["Ingestion"])
    async def ingest_upload(
        file: UploadFile = File(...),
        collection: str = Form(default="default"),
    ) -> Dict[str, Any]:
        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        res = ctr.ingestion.ingest_bytes(data, filename=file.filename or "upload.txt", collection=collection)
        if res.status == "error":
            raise HTTPException(status_code=400, detail=res.message)
        return res.model_dump()

    @app.post("/api/ingest/stream", tags=["Ingestion"])
    async def ingest_upload_stream(
        file: UploadFile = File(...),
        collection: str = Form(default="default"),
    ) -> StreamingResponse:
        data = await file.read()
        filename = file.filename or "upload.txt"
        if not data:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        def event_gen():
            q: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
            result_box: Dict[str, Any] = {}

            def cb(stage: str, pct: int) -> None:
                q.put({"stage": stage, "progress": pct, "filename": filename})

            def worker() -> None:
                try:
                    res = ctr.ingestion.ingest_bytes(data, filename=filename, collection=collection, progress_cb=cb)
                    result_box["result"] = res.model_dump()
                except Exception as exc:
                    result_box["result"] = {
                        "status": "error",
                        "source_file": filename,
                        "collection": collection,
                        "message": str(exc),
                    }
                finally:
                    q.put(None)

            yield f"data: {json.dumps({'stage': 'uploading', 'progress': 5, 'filename': filename})}\n\n"
            t = threading.Thread(target=worker, daemon=True)
            t.start()
            while True:
                item = q.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
            t.join(timeout=5.0)
            yield f"event: done\ndata: {json.dumps(result_box.get('result', {}))}\n\n"

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    @app.delete("/api/documents/{doc_id}", tags=["Ingestion"])
    def delete_document(doc_id: str) -> Dict[str, Any]:
        deleted = ctr.ingestion.delete_document(doc_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
        return {"deleted": True, "document": deleted}

    # --- Retrieval & Chunk Inspection ---
    @app.post("/api/search", tags=["Retrieval"])
    def search_documents(req: SearchRequest) -> Dict[str, Any]:
        chunks = ctr.retriever.search(
            query=req.query,
            collection=req.collection,
            top_k=req.top_k,
            filters=req.filters,
            mode=req.mode,
        )
        return {
            "query": req.query,
            "mode": req.mode,
            "count": len(chunks),
            "results": [c.model_dump() for c in chunks],
        }

    @app.get("/api/chunks/{chunk_id}", tags=["Retrieval"])
    def get_chunk(chunk_id: str) -> Dict[str, Any]:
        chunk = ctr.db.get_chunk_by_id(chunk_id)
        if not chunk:
            raise HTTPException(status_code=404, detail=f"Chunk '{chunk_id}' not found.")
        return {"chunk": chunk}

    # --- Q&A / Streaming Chat ---
    @app.post("/api/ask", response_model=AskResponse, tags=["Generation"])
    def ask(req: AskRequest) -> AskResponse:
        try:
            return ctr.rag.ask(req, persist_chat=True)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    @app.post("/api/chat/stream", tags=["Generation"])
    def chat_stream(req: AskRequest) -> StreamingResponse:
        def sse_gen():
            try:
                for ev in ctr.rag.ask_stream(req):
                    yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"
            except ValueError as ve:
                yield f"event: error\ndata: {json.dumps({'detail': str(ve)})}\n\n"
            except Exception as exc:
                yield f"event: error\ndata: {json.dumps({'detail': str(exc)})}\n\n"

        return StreamingResponse(sse_gen(), media_type="text/event-stream")

    # --- Skills (with hot reload) ---
    @app.get("/api/skills", tags=["Skills"])
    def list_skills() -> Dict[str, Any]:
        return {"skills": [s.model_dump() for s in ctr.skills.list_skills()]}

    @app.post("/api/skills/reload", tags=["Skills"])
    def reload_skills() -> Dict[str, Any]:
        loaded = ctr.skills.reload()
        return {"reloaded": True, "count": len(loaded), "skills": sorted(loaded.keys())}

    # --- Feedback & Traces ---
    @app.post("/api/feedback", tags=["Observability"])
    def submit_feedback(req: FeedbackRequest) -> Dict[str, Any]:
        saved = ctr.db.save_feedback(req.model_dump())
        return {"saved": True, "feedback": saved}

    @app.get("/api/feedback", tags=["Observability"])
    def list_feedback(limit: int = Query(default=50, ge=1, le=500)) -> Dict[str, Any]:
        return {
            "summary": ctr.db.get_feedback_summary(),
            "items": ctr.db.list_feedback(limit=limit),
        }

    @app.get("/api/feedback/export", tags=["Observability"])
    def export_feedback(rating: Optional[str] = Query(default=None, pattern="^(up|down)$")) -> JSONResponse:
        items = ctr.db.list_feedback(limit=500)
        if rating:
            items = [i for i in items if i["rating"] == rating]
        return JSONResponse(
            content={"count": len(items), "items": items},
            headers={"Content-Disposition": 'attachment; filename="feedback_export.json"'},
        )

    @app.get("/api/traces", tags=["Observability"])
    def list_traces(limit: int = Query(default=40, ge=1, le=200)) -> Dict[str, Any]:
        return {"traces": ctr.db.list_traces(limit=limit)}

    @app.get("/api/traces/{trace_id}", tags=["Observability"])
    def get_trace(trace_id: str) -> Dict[str, Any]:
        trace = ctr.db.get_trace_by_id(trace_id)
        if not trace:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
        return {"trace": trace}

    # --- Evaluation Summary (if eval report JSON exists) ---
    @app.get("/api/eval/latest", tags=["Evaluation"])
    def latest_eval() -> Dict[str, Any]:
        report_path = BASE_DIR / "data" / "eval_results.json"
        if not report_path.exists():
            return {"available": False, "message": "Run `python -m app.eval.run_eval` to generate metrics."}
        return {"available": True, "report": json.loads(report_path.read_text(encoding="utf-8"))}

    # --- MCP Streamable HTTP mounted on same app ---
    @app.get("/api/mcp/snippets", tags=["MCP"])
    def mcp_snippets() -> Dict[str, Any]:
        py_exec = sys.executable.replace("\\", "/")
        cwd = str(BASE_DIR).replace("\\", "/")
        return {
            "tools": TOOL_DEFINITIONS,
            "prompts": mcp_handler.list_prompts(),
            "resources_count": len(mcp_handler.list_resources()),
            "clients": {
                "claude_desktop": {
                    "mcpServers": {
                        ctr.settings.mcp.server_name: {
                            "command": py_exec,
                            "args": ["-m", "app.mcp_server.server", "--transport", "stdio"],
                            "cwd": cwd,
                            "env": {"MCP_AUTH_TOKEN": "<your-MCP_AUTH_TOKEN>"},
                        }
                    }
                },
                "cursor_http": {
                    "mcpServers": {
                        f"{ctr.settings.mcp.server_name}-http": {
                            "url": f"http://127.0.0.1:{ctr.settings.app.port}/mcp",
                            "headers": {"Authorization": "Bearer <your-MCP_AUTH_TOKEN>"},
                        }
                    }
                },
                "vscode_mcp": {
                    "servers": {
                        ctr.settings.mcp.server_name: {
                            "type": "stdio",
                            "command": py_exec,
                            "args": ["-m", "app.mcp_server.server", "--transport", "stdio"],
                        }
                    }
                },
                "mcp_inspector_cli": f"npx @modelcontextprotocol/inspector {py_exec} -m app.mcp_server.server --transport stdio",
            },
        }

    @app.get(ctr.settings.mcp.http_path, tags=["MCP"])
    def mcp_http_health() -> Dict[str, Any]:
        return {"status": "ok", "transport": "streamable-http", "server": ctr.settings.mcp.server_name}

    @app.delete(ctr.settings.mcp.http_path, tags=["MCP"])
    def mcp_http_close() -> Dict[str, Any]:
        return {"closed": True}

    @app.post(ctr.settings.mcp.http_path, tags=["MCP"])
    async def mcp_http_endpoint(request: Request, authorization: Optional[str] = Header(default=None)):
        if ctr.settings.mcp.require_auth:
            if not verify_bearer_token(ctr.settings.mcp_auth_token, authorization):
                raise HTTPException(
                    status_code=401,
                    detail="Unauthorized: Supply 'Authorization: Bearer <MCP_AUTH_TOKEN>' header.",
                )
        body = await request.json()
        resp = mcp_handler.handle_jsonrpc_payload(body, authenticated=True)
        if resp is None:
            return JSONResponse(status_code=202, content={"status": "accepted"})
        return JSONResponse(content=resp)

    # --- Serve React build (frontend/dist) ---
    react_dist = BASE_DIR / "frontend" / "dist"
    if react_dist.exists() and (react_dist / "index.html").exists():
        assets_dir = react_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="react-assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(str(react_dist / "index.html"))
    else:
        @app.get("/", include_in_schema=False)
        def index():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "Frontend build not found. Run `cd frontend && npm run build` to build the React UI."
                },
            )

    return app


app = create_app()
