"""SQLite persistence layer for collections, documents, chunks, embeddings, chats, feedback, and traces."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import numpy as np


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Database:
    """Thread-safe SQLite store supporting atomic incremental indexing and observability."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._version = 0
        self._init_schema()

    @property
    def version(self) -> str:
        """Cross-process index signature reflecting adds, updates, and deletes across API & MCP processes."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(MAX(updated_at), '') AS max_upd FROM documents"
            ).fetchone()
            chunk_row = conn.execute("SELECT COUNT(*) AS c_cnt FROM chunks").fetchone()
            return f"{self._version}:{row['cnt']}:{chunk_row['c_cnt']}:{row['max_upd']}"

    def _bump_version(self) -> None:
        self._version += 1

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS collections (
                    name TEXT PRIMARY KEY,
                    description TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    source_file TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    collection TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    page_count INTEGER NOT NULL DEFAULT 1,
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    ingest_date TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(collection, source_file)
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL,
                    source_file TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    section_heading TEXT NOT NULL,
                    collection TEXT NOT NULL,
                    ingest_date TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    has_table INTEGER NOT NULL DEFAULT 0,
                    token_estimate INTEGER NOT NULL DEFAULT 0,
                    embedding_blob BLOB,
                    embedding_dim INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (doc_id) REFERENCES documents(doc_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_collection ON chunks(collection);
                CREATE INDEX IF NOT EXISTS idx_chunks_source ON chunks(source_file);
                CREATE INDEX IF NOT EXISTS idx_chunks_date ON chunks(ingest_date);
                CREATE INDEX IF NOT EXISTS idx_docs_collection ON documents(collection);

                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    collection TEXT DEFAULT 'default',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    trace_id TEXT,
                    citations_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS feedback (
                    feedback_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    rating TEXT NOT NULL,
                    comment TEXT DEFAULT '',
                    question TEXT DEFAULT '',
                    answer TEXT DEFAULT '',
                    skill_used TEXT DEFAULT '',
                    collection TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS query_traces (
                    trace_id TEXT PRIMARY KEY,
                    conversation_id TEXT,
                    question TEXT NOT NULL,
                    rewritten_query TEXT,
                    collection TEXT,
                    skill_used TEXT,
                    skill_reason TEXT,
                    mode TEXT,
                    provider TEXT,
                    model TEXT,
                    refused INTEGER NOT NULL DEFAULT 0,
                    retrieved_chunks_json TEXT NOT NULL,
                    prompt_preview TEXT,
                    answer TEXT,
                    latency_ms REAL,
                    ttft_ms REAL,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    estimated_cost_usd REAL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO collections (name, description, created_at) VALUES (?, ?, ?)",
                ("default", "Default document collection", utc_now_iso()),
            )

    # --- Collections ---
    def ensure_collection(self, name: str, description: str = "") -> Dict[str, Any]:
        clean = name.strip()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO collections (name, description, created_at) VALUES (?, ?, ?)",
                (clean, description, utc_now_iso()),
            )
            row = conn.execute("SELECT * FROM collections WHERE name = ?", (clean,)).fetchone()
            return dict(row)

    def list_collections(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.name,
                    c.description,
                    c.created_at,
                    COUNT(DISTINCT d.doc_id) AS document_count,
                    COALESCE(SUM(d.chunk_count), 0) AS chunk_count
                FROM collections c
                LEFT JOIN documents d ON c.name = d.collection
                GROUP BY c.name
                ORDER BY c.name ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_collection(self, name: str) -> bool:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM chunks WHERE collection = ?", (name,))
            conn.execute("DELETE FROM documents WHERE collection = ?", (name,))
            cur = conn.execute("DELETE FROM collections WHERE name = ?", (name,))
            if cur.rowcount > 0:
                self._bump_version()
            return cur.rowcount > 0

    # --- Documents & Incremental Indexing ---
    def get_document_by_source(self, collection: str, source_file: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE collection = ? AND source_file = ?",
                (collection, source_file),
            ).fetchone()
            return dict(row) if row else None

    def get_document_by_hash(self, collection: str, content_hash: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE collection = ? AND content_hash = ?",
                (collection, content_hash),
            ).fetchone()
            return dict(row) if row else None

    def upsert_document_with_chunks(
        self,
        doc_id: str,
        source_file: str,
        file_type: str,
        collection: str,
        content_hash: str,
        page_count: int,
        file_size_bytes: int,
        ingest_date: str,
        chunks: List[Dict[str, Any]],
        embeddings: np.ndarray,
    ) -> None:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO collections (name, description, created_at) VALUES (?, ?, ?)",
                (collection, f"Auto-created collection '{collection}'", now),
            )
            # Remove previous chunks for this doc_id if updating
            conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            conn.execute(
                """
                INSERT INTO documents
                    (doc_id, source_file, file_type, collection, content_hash, chunk_count, page_count, file_size_bytes, ingest_date, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    file_type = excluded.file_type,
                    content_hash = excluded.content_hash,
                    chunk_count = excluded.chunk_count,
                    page_count = excluded.page_count,
                    file_size_bytes = excluded.file_size_bytes,
                    ingest_date = excluded.ingest_date,
                    updated_at = excluded.updated_at
                """,
                (
                    doc_id,
                    source_file,
                    file_type,
                    collection,
                    content_hash,
                    len(chunks),
                    page_count,
                    file_size_bytes,
                    ingest_date,
                    now,
                ),
            )

            rows_to_insert = []
            for idx, ch in enumerate(chunks):
                vec = embeddings[idx].astype(np.float32) if len(embeddings) > idx else None
                blob = vec.tobytes() if vec is not None else None
                dim = int(vec.shape[0]) if vec is not None else 0
                rows_to_insert.append(
                    (
                        ch["chunk_id"],
                        doc_id,
                        ch["source_file"],
                        ch["page"],
                        ch["section_heading"],
                        ch["collection"],
                        ch["ingest_date"],
                        ch["chunk_index"],
                        ch["content"],
                        1 if ch.get("has_table") else 0,
                        ch.get("token_estimate", max(1, len(ch["content"]) // 4)),
                        blob,
                        dim,
                    )
                )
            conn.executemany(
                """
                INSERT INTO chunks
                    (chunk_id, doc_id, source_file, page, section_heading, collection, ingest_date,
                     chunk_index, content, has_table, token_estimate, embedding_blob, embedding_dim)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )
            self._bump_version()

    def delete_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            conn.execute("DELETE FROM documents WHERE doc_id = ?", (doc_id,))
            self._bump_version()
            return dict(row)

    def list_documents(self, collection: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if collection:
                rows = conn.execute(
                    "SELECT * FROM documents WHERE collection = ? ORDER BY updated_at DESC",
                    (collection,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM documents ORDER BY collection ASC, updated_at DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_chunks(
        self,
        collection: Optional[str] = None,
        source: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], List[Optional[np.ndarray]]]:
        clauses = []
        params: List[Any] = []
        if collection and collection.lower() != "all":
            clauses.append("collection = ?")
            params.append(collection)
        if source:
            clauses.append("LOWER(source_file) LIKE ?")
            params.append(f"%{source.lower()}%")
        if date_from:
            clauses.append("ingest_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("ingest_date <= ?")
            params.append(date_to)

        sql = "SELECT * FROM chunks"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY doc_id ASC, chunk_index ASC"

        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        chunks: List[Dict[str, Any]] = []
        vectors: List[Optional[np.ndarray]] = []
        for r in rows:
            d = dict(r)
            blob = d.pop("embedding_blob", None)
            dim = d.pop("embedding_dim", 0)
            d["has_table"] = bool(d.get("has_table", 0))
            chunks.append(d)
            if blob and dim > 0:
                vectors.append(np.frombuffer(blob, dtype=np.float32).copy())
            else:
                vectors.append(None)
        return chunks, vectors

    def get_chunks_by_doc_id(self, doc_id: str) -> List[Dict[str, Any]]:
        """Indexed lookup returning ordered chunks for a single document (used by MCP resources/read)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT chunk_id, doc_id, source_file, page, section_heading, collection,
                       ingest_date, chunk_index, content, has_table, token_estimate
                FROM chunks WHERE doc_id = ?
                ORDER BY chunk_index ASC
                """,
                (doc_id,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["has_table"] = bool(d.get("has_table", 0))
            out.append(d)
        return out

    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT chunk_id, doc_id, source_file, page, section_heading, collection,
                       ingest_date, chunk_index, content, has_table, token_estimate
                FROM chunks WHERE chunk_id = ?
                """,
                (chunk_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["has_table"] = bool(d.get("has_table", 0))
            return d

    # --- Conversations & Messages ---
    def ensure_conversation(self, conversation_id: Optional[str], collection: str = "default") -> str:
        cid = conversation_id or str(uuid.uuid4())
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO conversations (conversation_id, collection, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, collection, now, now),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (now, cid),
            )
        return cid

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        trace_id: Optional[str] = None,
        citations: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        mid = str(uuid.uuid4())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (message_id, conversation_id, role, content, trace_id, citations_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    conversation_id,
                    role,
                    content,
                    trace_id,
                    json.dumps(citations or [], ensure_ascii=False),
                    utc_now_iso(),
                ),
            )
        return mid

    def get_conversation_messages(self, conversation_id: str, limit: int = 12) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, trace_id, citations_json, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (conversation_id, limit),
            ).fetchall()
        result = []
        for r in reversed(rows):
            d = dict(r)
            d["citations"] = json.loads(d.pop("citations_json", "[]") or "[]")
            result.append(d)
        return result

    # --- Feedback ---
    def save_feedback(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        fid = str(uuid.uuid4())
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO feedback (feedback_id, trace_id, rating, comment, question, answer, skill_used, collection, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fid,
                    payload["trace_id"],
                    payload["rating"],
                    payload.get("comment", ""),
                    payload.get("question", ""),
                    payload.get("answer", ""),
                    payload.get("skill_used", ""),
                    payload.get("collection", ""),
                    now,
                ),
            )
        return {"feedback_id": fid, **payload, "created_at": now}

    def list_feedback(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM feedback ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_feedback_summary(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN rating = 'up' THEN 1 ELSE 0 END) AS thumbs_up,
                    SUM(CASE WHEN rating = 'down' THEN 1 ELSE 0 END) AS thumbs_down
                FROM feedback
                """
            ).fetchone()
            return {
                "total": int(row["total"] or 0),
                "thumbs_up": int(row["thumbs_up"] or 0),
                "thumbs_down": int(row["thumbs_down"] or 0),
            }

    # --- Traces ---
    def save_trace(self, trace: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO query_traces
                    (trace_id, conversation_id, question, rewritten_query, collection, skill_used, skill_reason,
                     mode, provider, model, refused, retrieved_chunks_json, prompt_preview, answer,
                     latency_ms, ttft_ms, input_tokens, output_tokens, estimated_cost_usd, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace["trace_id"],
                    trace.get("conversation_id"),
                    trace["question"],
                    trace.get("rewritten_query", ""),
                    trace.get("collection", ""),
                    trace.get("skill_used", ""),
                    trace.get("skill_reason", ""),
                    trace.get("mode", "hybrid_rerank"),
                    trace.get("provider", ""),
                    trace.get("model", ""),
                    1 if trace.get("refused") else 0,
                    json.dumps(trace.get("retrieved_chunks", []), ensure_ascii=False),
                    trace.get("prompt_preview", ""),
                    trace.get("answer", ""),
                    trace.get("latency_ms", 0.0),
                    trace.get("ttft_ms", 0.0),
                    trace.get("input_tokens", 0),
                    trace.get("output_tokens", 0),
                    trace.get("estimated_cost_usd", 0.0),
                    trace.get("created_at", utc_now_iso()),
                ),
            )

    def get_trace_by_id(self, trace_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM query_traces WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["refused"] = bool(d.get("refused", 0))
        d["retrieved_chunks"] = json.loads(d.pop("retrieved_chunks_json", "[]") or "[]")
        return d

    def list_traces(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM query_traces ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["refused"] = bool(d.get("refused", 0))
            d["retrieved_chunks"] = json.loads(d.pop("retrieved_chunks_json", "[]") or "[]")
            out.append(d)
        return out
