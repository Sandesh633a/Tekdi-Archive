"""Multi-format document parsers with heading awareness and table extraction as Markdown."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from bs4 import BeautifulSoup, Tag


@dataclass
class ParsedBlock:
    """Logical element extracted from a document page."""

    text: str
    block_type: str = "paragraph"  # heading | paragraph | table
    heading_level: int = 0
    page: int = 1


@dataclass
class ParsedPage:
    page_number: int
    blocks: List[ParsedBlock] = field(default_factory=list)


@dataclass
class ParsedDocument:
    source_file: str
    file_type: str
    pages: List[ParsedPage]


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".markdown", ".html", ".htm", ".txt"}


def rows_to_markdown_table(rows: List[List[str]]) -> str:
    """Convert a 2D list of cells into a readable Markdown table."""
    cleaned = []
    for row in rows:
        cells = [re.sub(r"\s+", " ", (c or "")).strip().replace("|", "\\|") for c in row]
        if any(cells):
            cleaned.append(cells)
    if not cleaned:
        return ""
    max_cols = max(len(r) for r in cleaned)
    normalized = [r + [""] * (max_cols - len(r)) for r in cleaned]
    header = normalized[0]
    sep = ["---"] * max_cols
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for r in normalized[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def _looks_like_heading(line: str) -> Optional[int]:
    stripped = line.strip()
    if not stripped or len(stripped) > 120:
        return None
    md_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
    if md_match:
        return len(md_match.group(1))
    # Numbered spec heading e.g. "1. Introduction", "2.3 API Limits"
    if re.match(r"^\d+(\.\d+){0,3}\.?\s+[A-Z][^\n.;:]{2,80}$", stripped):
        return 2
    # Short ALL-CAPS heading line
    if len(stripped) >= 4 and stripped.isupper() and any(c.isalpha() for c in stripped):
        return 2
    return None


def parse_pdf(path: Path) -> ParsedDocument:
    """Parse PDF via PyMuPDF (with table extraction in true reading order) or fallback to pypdf."""
    pages: List[ParsedPage] = []
    try:
        import pymupdf

        doc = pymupdf.open(str(path))
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            page_num = page_idx + 1
            positioned: List[tuple[float, float, ParsedBlock]] = []

            # Extract tables as Markdown first and collect their bounding boxes + top-left position
            table_bboxes = []
            try:
                finder = page.find_tables()
                for tbl in finder.tables:
                    rows = tbl.extract()
                    md_tbl = rows_to_markdown_table(rows)
                    if md_tbl:
                        rect = pymupdf.Rect(tbl.bbox)
                        table_bboxes.append(rect)
                        positioned.append(
                            (round(rect.y0, 1), round(rect.x0, 1), ParsedBlock(text=md_tbl, block_type="table", page=page_num))
                        )
            except Exception:
                # Some PDFs lack table grid lines; continue gracefully with text extraction
                pass

            # Extract text blocks outside table bounding boxes to avoid duplication
            raw_blocks = page.get_text("blocks")
            for b in raw_blocks:
                if len(b) >= 7 and b[6] != 0:  # skip image blocks
                    continue
                rect = pymupdf.Rect(b[0], b[1], b[2], b[3])
                if any(
                    rect.intersects(tb) and (rect & tb).get_area() > 0.45 * max(rect.get_area(), 1.0)
                    for tb in table_bboxes
                ):
                    continue
                txt = (b[4] or "").strip()
                if not txt:
                    continue
                y_pos, x_pos = round(b[1], 1), round(b[0], 1)
                lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
                if len(lines) == 1:
                    lvl = _looks_like_heading(lines[0])
                    if lvl:
                        positioned.append(
                            (y_pos, x_pos, ParsedBlock(text=lines[0].lstrip("# ").strip(), block_type="heading", heading_level=lvl, page=page_num))
                        )
                        continue
                # Preserve heading transitions inside multi-line text blocks
                para_buf: List[str] = []
                offset = 0.0
                for ln in lines:
                    lvl = _looks_like_heading(ln)
                    if lvl:
                        if para_buf:
                            positioned.append((y_pos + offset, x_pos, ParsedBlock(text=" ".join(para_buf), block_type="paragraph", page=page_num)))
                            para_buf = []
                            offset += 0.01
                        positioned.append((y_pos + offset, x_pos, ParsedBlock(text=ln.lstrip("# ").strip(), block_type="heading", heading_level=lvl, page=page_num)))
                        offset += 0.01
                    else:
                        para_buf.append(ln)
                if para_buf:
                    positioned.append((y_pos + offset, x_pos, ParsedBlock(text=" ".join(para_buf), block_type="paragraph", page=page_num)))

            # Sort tables and text blocks together in true top-to-bottom reading order
            positioned.sort(key=lambda item: (item[0], item[1]))
            blocks = [item[2] for item in positioned]
            pages.append(ParsedPage(page_number=page_num, blocks=blocks))
        doc.close()
    except ImportError:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        for page_idx, page in enumerate(reader.pages):
            txt = page.extract_text() or ""
            blocks = _parse_plain_text_blocks(txt, page_num=page_idx + 1)
            pages.append(ParsedPage(page_number=page_idx + 1, blocks=blocks))

    if not pages:
        pages.append(ParsedPage(page_number=1, blocks=[]))
    return ParsedDocument(source_file=path.name, file_type="pdf", pages=pages)


def parse_docx(path: Path) -> ParsedDocument:
    """Parse DOCX preserving document order for headings, paragraphs, and tables."""
    from docx import Document as DocxDocument
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = DocxDocument(str(path))
    pages: List[ParsedPage] = []
    current_blocks: List[ParsedBlock] = []
    page_num = 1

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            p = Paragraph(child, doc)
            text = (p.text or "").strip()
            # Explicit page break detection
            has_break = "w:br" in child.xml and 'w:type="page"' in child.xml
            if text:
                style_name = (p.style.name if p.style else "") or ""
                if style_name.lower().startswith("heading") or style_name.lower() == "title":
                    digits = re.findall(r"\d+", style_name)
                    lvl = int(digits[0]) if digits else 1
                    current_blocks.append(
                        ParsedBlock(text=text, block_type="heading", heading_level=lvl, page=page_num)
                    )
                else:
                    current_blocks.append(
                        ParsedBlock(text=text, block_type="paragraph", page=page_num)
                    )
            if has_break and current_blocks:
                pages.append(ParsedPage(page_number=page_num, blocks=current_blocks))
                current_blocks = []
                page_num += 1
        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            md_tbl = rows_to_markdown_table(rows)
            if md_tbl:
                current_blocks.append(ParsedBlock(text=md_tbl, block_type="table", page=page_num))

    if current_blocks or not pages:
        pages.append(ParsedPage(page_number=page_num, blocks=current_blocks))

    return ParsedDocument(source_file=path.name, file_type="docx", pages=pages)


def parse_markdown(path: Path) -> ParsedDocument:
    """Parse Markdown keeping headings, paragraphs, code blocks, and pipe tables intact."""
    text = path.read_text(encoding="utf-8", errors="replace")
    # Support explicit page breaks via "---page---" or form feed "\f"
    raw_pages = re.split(r"\f|<!--\s*pagebreak\s*-->", text)
    pages: List[ParsedPage] = []

    for idx, page_text in enumerate(raw_pages):
        page_num = idx + 1
        blocks = _parse_markdown_blocks(page_text, page_num=page_num)
        pages.append(ParsedPage(page_number=page_num, blocks=blocks))

    return ParsedDocument(source_file=path.name, file_type="md", pages=pages)


def _parse_markdown_blocks(text: str, page_num: int = 1) -> List[ParsedBlock]:
    blocks: List[ParsedBlock] = []
    lines = text.splitlines()
    i = 0
    para_buf: List[str] = []

    def flush_para() -> None:
        nonlocal para_buf
        if para_buf:
            joined = "\n".join(para_buf).strip()
            if joined:
                blocks.append(ParsedBlock(text=joined, block_type="paragraph", page=page_num))
            para_buf = []

    while i < len(lines):
        ln = lines[i]
        stripped = ln.strip()

        # Fenced code block
        if stripped.startswith("```"):
            flush_para()
            code_lines = [ln]
            i += 1
            while i < len(lines):
                code_lines.append(lines[i])
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                i += 1
            blocks.append(ParsedBlock(text="\n".join(code_lines), block_type="paragraph", page=page_num))
            continue

        # Markdown heading
        h_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if h_match:
            flush_para()
            blocks.append(
                ParsedBlock(
                    text=h_match.group(2).strip(),
                    block_type="heading",
                    heading_level=len(h_match.group(1)),
                    page=page_num,
                )
            )
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and stripped.endswith("|") and i + 1 < len(lines) and "|" in lines[i + 1]:
            flush_para()
            tbl_lines = [ln]
            i += 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            blocks.append(ParsedBlock(text="\n".join(tbl_lines).strip(), block_type="table", page=page_num))
            continue

        # Blank line separates paragraphs
        if not stripped:
            flush_para()
            i += 1
            continue

        para_buf.append(ln)
        i += 1

    flush_para()
    return blocks


def parse_html(path: Path) -> ParsedDocument:
    """Parse HTML extracting headings, readable paragraphs/lists, and tables as Markdown."""
    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer"]):
        tag.decompose()

    body = soup.body or soup
    blocks: List[ParsedBlock] = []

    def walk(node: Tag) -> None:
        for child in node.children:
            if not isinstance(child, Tag):
                continue
            name = child.name.lower()
            if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
                txt = child.get_text(" ", strip=True)
                if txt:
                    blocks.append(
                        ParsedBlock(text=txt, block_type="heading", heading_level=int(name[1]), page=1)
                    )
            elif name == "table":
                rows: List[List[str]] = []
                for tr in child.find_all("tr"):
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                    if cells:
                        rows.append(cells)
                md_tbl = rows_to_markdown_table(rows)
                if md_tbl:
                    blocks.append(ParsedBlock(text=md_tbl, block_type="table", page=1))
            elif name in {"ul", "ol"}:
                items = [f"- {li.get_text(' ', strip=True)}" for li in child.find_all("li", recursive=False)]
                if items:
                    blocks.append(ParsedBlock(text="\n".join(items), block_type="paragraph", page=1))
            elif name in {"p", "pre", "blockquote"}:
                txt = child.get_text(" ", strip=True)
                if txt:
                    blocks.append(ParsedBlock(text=txt, block_type="paragraph", page=1))
            else:
                walk(child)

    walk(body)
    if not blocks:
        raw_text = body.get_text("\n", strip=True)
        blocks = _parse_plain_text_blocks(raw_text, page_num=1)

    return ParsedDocument(source_file=path.name, file_type="html", pages=[ParsedPage(page_number=1, blocks=blocks)])


def _parse_plain_text_blocks(text: str, page_num: int = 1) -> List[ParsedBlock]:
    blocks: List[ParsedBlock] = []
    # Keep markdown-like pipe tables intact inside plain text too
    if "|" in text and "---" in text:
        return _parse_markdown_blocks(text, page_num=page_num)

    paragraphs = re.split(r"\n\s*\n", text.strip())
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        if len(lines) == 1:
            lvl = _looks_like_heading(lines[0])
            if lvl:
                blocks.append(ParsedBlock(text=lines[0].lstrip("# ").strip(), block_type="heading", heading_level=lvl, page=page_num))
                continue
        if len(lines) > 1 and _looks_like_heading(lines[0]):
            blocks.append(ParsedBlock(text=lines[0].lstrip("# ").strip(), block_type="heading", heading_level=2, page=page_num))
            rest = "\n".join(lines[1:]).strip()
            if rest:
                blocks.append(ParsedBlock(text=rest, block_type="paragraph", page=page_num))
        else:
            blocks.append(ParsedBlock(text="\n".join(lines), block_type="paragraph", page=page_num))
    return blocks


def parse_txt(path: Path) -> ParsedDocument:
    text = path.read_text(encoding="utf-8", errors="replace")
    raw_pages = text.split("\f")
    pages = [
        ParsedPage(page_number=i + 1, blocks=_parse_plain_text_blocks(pt, page_num=i + 1))
        for i, pt in enumerate(raw_pages)
    ]
    return ParsedDocument(source_file=path.name, file_type="txt", pages=pages)


def parse_document(path: Path) -> ParsedDocument:
    """Dispatch document parser by file extension."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return parse_pdf(path)
    if ext == ".docx":
        return parse_docx(path)
    if ext in {".md", ".markdown"}:
        return parse_markdown(path)
    if ext in {".html", ".htm"}:
        return parse_html(path)
    if ext == ".txt":
        return parse_txt(path)
    raise ValueError(
        f"Unsupported file format '{ext}'. Supported formats: {sorted(SUPPORTED_EXTENSIONS)}"
    )
