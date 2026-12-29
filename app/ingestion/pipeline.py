"""Incremental ingestion pipeline with SHA-256 deduplication, update, and deletion."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path
from typing import Callable, List, Optional

from app.config import Settings
from app.db import Database, utc_today
from app.ingestion.chunker import chunk_document
from app.ingestion.parsers import SUPPORTED_EXTENSIONS, parse_document
from app.logging_utils import get_logger, log_event
from app.models import IngestResult
from app.retrieval.embeddings import BaseEmbedder

logger = get_logger("ingestion")


def compute_file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def make_doc_id(collection: str, source_file: str) -> str:
    return hashlib.sha1(f"{collection}::{source_file}".encode("utf-8")).hexdigest()[:16]


class IngestionPipeline:
    """Handles incremental add, update, dedup, and delete without rebuilding the index."""

    def __init__(self, settings: Settings, db: Database, embedder: BaseEmbedder):
        self.settings = settings
        self.db = db
        self.embedder = embedder

    def ingest_file(
        self,
        file_path: Path,
        collection: Optional[str] = None,
        source_name: Optional[str] = None,
        ingest_date: Optional[str] = None,
        progress_cb: Optional[Callable[[str, int], None]] = None,
    ) -> IngestResult:
        col = (collection or self.settings.retrieval.default_collection).strip()
        src = source_name or file_path.name
        date_str = ingest_date or utc_today()

        def notify(stage: str, pct: int) -> None:
            if progress_cb:
                progress_cb(stage, pct)

        if not file_path.exists():
            return IngestResult(
                status="error",
                source_file=src,
                collection=col,
                message=f"File not found: {file_path}",
            )

        if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            return IngestResult(
                status="error",
                source_file=src,
                collection=col,
                message=f"Unsupported extension '{file_path.suffix}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}",
            )

        notify("hashing", 10)
        content_hash = compute_file_hash(file_path)
        existing_same_source = self.db.get_document_by_source(col, src)
        existing_same_hash = self.db.get_document_by_hash(col, content_hash)

        # Duplicate check (exact same bytes already indexed in this collection)
        if existing_same_hash:
            log_event(logger, "Skipped duplicate document", source_file=src, collection=col, hash=content_hash[:10])
            notify("done", 100)
            return IngestResult(
                status="skipped_duplicate",
                doc_id=existing_same_hash["doc_id"],
                source_file=src,
                collection=col,
                chunk_count=existing_same_hash["chunk_count"],
                page_count=existing_same_hash["page_count"],
                message=f"Duplicate content matches already indexed '{existing_same_hash['source_file']}'.",
            )

        is_update = existing_same_source is not None
        doc_id = existing_same_source["doc_id"] if is_update else make_doc_id(col, src)

        try:
            notify("parsing", 30)
            parsed = parse_document(file_path)
            parsed.source_file = src

            notify("chunking", 55)
            chunks = chunk_document(
                parsed=parsed,
                doc_id=doc_id,
                collection=col,
                ingest_date=date_str,
                cfg=self.settings.ingestion,
            )

            notify("embedding", 80)
            texts = [c.content for c in chunks]
            vectors = self.embedder.embed_documents(texts)

            notify("indexing", 92)
            self.db.upsert_document_with_chunks(
                doc_id=doc_id,
                source_file=src,
                file_type=parsed.file_type,
                collection=col,
                content_hash=content_hash,
                page_count=len(parsed.pages),
                file_size_bytes=file_path.stat().st_size,
                ingest_date=date_str,
                chunks=[c.model_dump() for c in chunks],
                embeddings=vectors,
            )

            status = "updated" if is_update else "indexed"
            log_event(
                logger,
                f"Document {status}",
                doc_id=doc_id,
                source_file=src,
                collection=col,
                pages=len(parsed.pages),
                chunks=len(chunks),
            )
            notify("done", 100)
            return IngestResult(
                status=status,
                doc_id=doc_id,
                source_file=src,
                collection=col,
                chunk_count=len(chunks),
                page_count=len(parsed.pages),
                message=f"Successfully {status} {len(chunks)} chunks across {len(parsed.pages)} page(s).",
            )
        except Exception as exc:
            log_event(logger, "Ingestion failed", source_file=src, collection=col, error=str(exc))
            return IngestResult(
                status="error",
                doc_id=doc_id,
                source_file=src,
                collection=col,
                message=f"Failed to ingest '{src}': {exc}",
            )

    def ingest_bytes(
        self,
        data: bytes,
        filename: str,
        collection: Optional[str] = None,
        ingest_date: Optional[str] = None,
        progress_cb: Optional[Callable[[str, int], None]] = None,
    ) -> IngestResult:
        suffix = Path(filename).suffix.lower() or ".txt"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            return self.ingest_file(
                tmp_path,
                collection=collection,
                source_name=Path(filename).name,
                ingest_date=ingest_date,
                progress_cb=progress_cb,
            )
        finally:
            tmp_path.unlink(missing_ok=True)

    def ingest_directory(self, directory: Path, collection: Optional[str] = None) -> List[IngestResult]:
        results: List[IngestResult] = []
        for path in sorted(directory.rglob("*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                results.append(self.ingest_file(path, collection=collection))
        return results

    def delete_document(self, doc_id: str) -> Optional[dict]:
        deleted = self.db.delete_document(doc_id)
        if deleted:
            log_event(logger, "Document deleted", doc_id=doc_id, source_file=deleted["source_file"], collection=deleted["collection"])
        return deleted
