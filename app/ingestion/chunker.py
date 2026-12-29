"""Structure-aware chunker respecting headings, paragraph boundaries, and tables.

Default rationale (documented in docs/01_solution_architecture_and_design.md):
- chunk_size = 800 characters (~180-200 tokens): keeps each chunk focused on a single
  policy rule, table, or technical parameter group so BM25 and dense vectors avoid
  topic dilution while still giving sufficient surrounding context for citations.
- chunk_overlap = 140 characters (~17.5%): preserves facts that span adjacent chunks
  without bloating index size or creating excessive near-duplicate top-k hits.
- respect_headings = True: flushes the active chunk when a heading changes, ensuring
  accurate `section_heading` metadata and clean semantic boundaries.
- preserve_tables = True: keeps Markdown tables intact up to max_table_chars (1800) so
  numeric thresholds and headers never separate from their rows.
"""

from __future__ import annotations

import hashlib
import re
from typing import List

from app.config import IngestionConfig
from app.ingestion.parsers import ParsedDocument
from app.models import ChunkRecord


def _split_oversized_text(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Split long prose on sentence or word boundaries with character overlap."""
    if len(text) <= chunk_size:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: List[str] = []
    current = ""

    for sent in sentences:
        if not current:
            current = sent
        elif len(current) + 1 + len(sent) <= chunk_size:
            current += " " + sent
        else:
            chunks.append(current.strip())
            tail = current[-overlap:].strip() if overlap > 0 else ""
            # Start overlap on a clean word boundary
            if tail and " " in tail:
                tail = tail[tail.find(" ") + 1 :]
            current = (tail + " " + sent).strip() if tail else sent

    if current.strip():
        chunks.append(current.strip())

    # Hard split if a single sentence itself exceeds chunk_size
    final_chunks: List[str] = []
    for ch in chunks:
        if len(ch) <= chunk_size:
            final_chunks.append(ch)
        else:
            step = max(1, chunk_size - overlap)
            for start in range(0, len(ch), step):
                part = ch[start : start + chunk_size].strip()
                if part:
                    final_chunks.append(part)
                if start + chunk_size >= len(ch):
                    break
    return final_chunks


def _split_large_table(table_md: str, max_table_chars: int) -> List[str]:
    """Split oversized Markdown tables by rows while repeating header + separator."""
    if len(table_md) <= max_table_chars:
        return [table_md]
    lines = table_md.splitlines()
    if len(lines) < 3:
        return [table_md]

    header = lines[:2]
    data_rows = lines[2:]
    header_len = sum(len(l) + 1 for l in header)
    parts: List[str] = []
    buf: List[str] = []
    buf_len = header_len

    for row in data_rows:
        if buf and buf_len + len(row) + 1 > max_table_chars:
            parts.append("\n".join(header + buf))
            buf = [row]
            buf_len = header_len + len(row) + 1
        else:
            buf.append(row)
            buf_len += len(row) + 1
    if buf:
        parts.append("\n".join(header + buf))
    return parts


def make_chunk_id(doc_id: str, chunk_index: int, content: str) -> str:
    digest = hashlib.sha1(f"{doc_id}:{chunk_index}:{content[:80]}".encode("utf-8")).hexdigest()[:12]
    return f"{doc_id}_c{chunk_index}_{digest}"


def chunk_document(
    parsed: ParsedDocument,
    doc_id: str,
    collection: str,
    ingest_date: str,
    cfg: IngestionConfig,
) -> List[ChunkRecord]:
    """Convert a ParsedDocument into structured ChunkRecords with full metadata."""
    records: List[ChunkRecord] = []
    heading_stack: List[tuple[int, str]] = []
    current_heading = "General"
    buffer: List[str] = []
    buffer_page = 1
    buffer_has_table = False

    def flush(force: bool = False) -> None:
        nonlocal buffer, buffer_has_table
        if not buffer:
            return
        text = "\n\n".join(buffer).strip()
        buffer = []
        has_tbl = buffer_has_table
        buffer_has_table = False
        if len(text) < cfg.min_chunk_chars and not force:
            return
        # Prepend section heading context line to improve retrieval precision
        if current_heading and current_heading != "General" and not text.startswith(current_heading):
            enriched = f"[{current_heading}]\n{text}"
        else:
            enriched = text
        idx = len(records)
        records.append(
            ChunkRecord(
                chunk_id=make_chunk_id(doc_id, idx, enriched),
                doc_id=doc_id,
                source_file=parsed.source_file,
                page=buffer_page,
                section_heading=current_heading,
                collection=collection,
                ingest_date=ingest_date,
                chunk_index=idx,
                content=enriched,
                has_table=has_tbl,
                token_estimate=max(1, len(enriched) // 4),
            )
        )

    for page in parsed.pages:
        for block in page.blocks:
            btext = block.text.strip()
            if not btext:
                continue

            if block.block_type == "heading":
                if cfg.respect_headings:
                    flush()
                lvl = max(1, block.heading_level or 2)
                heading_stack = [(l, h) for (l, h) in heading_stack if l < lvl]
                heading_stack.append((lvl, btext))
                current_heading = " > ".join(h for _, h in heading_stack)
                buffer_page = page.page_number
                continue

            if block.block_type == "table" and cfg.preserve_tables:
                cur_len = sum(len(x) for x in buffer)
                if cur_len > 0 and cur_len + len(btext) > cfg.max_table_chars:
                    flush()
                if len(btext) > cfg.max_table_chars:
                    flush()
                    for part in _split_large_table(btext, cfg.max_table_chars):
                        buffer = [part]
                        buffer_page = page.page_number
                        buffer_has_table = True
                        flush(force=True)
                else:
                    if not buffer:
                        buffer_page = page.page_number
                    buffer.append(btext)
                    buffer_has_table = True
                    if sum(len(x) for x in buffer) >= cfg.chunk_size:
                        flush()
                continue

            # Regular paragraph block
            if not buffer:
                buffer_page = page.page_number

            cur_len = sum(len(x) for x in buffer)
            if cur_len + len(btext) <= cfg.chunk_size:
                buffer.append(btext)
                continue

            # Flush existing buffer and keep sentence-level overlap if not a heading/table boundary
            if buffer:
                prev_text = "\n\n".join(buffer)
                was_table = buffer_has_table
                flush()
                if cfg.chunk_overlap > 0 and not was_table and not prev_text.startswith("|"):
                    tail = prev_text[-cfg.chunk_overlap :].strip()
                    if " " in tail:
                        tail = tail[tail.find(" ") + 1 :]
                else:
                    tail = ""
            else:
                tail = ""

            pieces = _split_oversized_text(btext, cfg.chunk_size, cfg.chunk_overlap)
            if len(pieces) == 1:
                buffer = ([tail, pieces[0]] if tail else [pieces[0]])
                buffer_page = page.page_number
            else:
                for p_idx, piece in enumerate(pieces):
                    buffer = ([tail, piece] if (p_idx == 0 and tail) else [piece])
                    buffer_page = page.page_number
                    flush(force=True)

        # Page boundary: flush when switching pages so citations stay tightly bound to page numbers
        flush()

    flush(force=bool(not records))
    return records
