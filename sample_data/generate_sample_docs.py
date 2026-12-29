"""Generate realistic multi-format sample corpus (PDF, DOCX, MD, HTML, TXT) with tables."""

from __future__ import annotations

from pathlib import Path

BASE = Path(__file__).resolve().parent / "corpus"


def generate_pdf(path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    doc = SimpleDocTemplate(str(path), pagesize=letter, topMargin=0.7 * inch, bottomMargin=0.7 * inch)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=colors.HexColor("#0f4c81"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#1d4ed8"))
    body = styles["BodyText"]

    story = [
        Paragraph("1. HR Remote Work and Leave Policy", h1),
        Spacer(1, 8),
        Paragraph(
            "Tekdi Technologies supports a hybrid work model. Eligible full-time employees may work remotely "
            "up to 3 days per week after completing their 90-day probation period. Core collaboration hours "
            "are 10:30 AM to 4:00 PM IST across all engineering and product teams.",
            body,
        ),
        Spacer(1, 10),
        Paragraph("2. Annual Leave Allowances", h2),
        Spacer(1, 6),
        Paragraph(
            "The table below defines annual paid leave entitlements, carry-forward caps, and advance notice requirements.",
            body,
        ),
        Spacer(1, 8),
    ]

    leave_table = Table(
        [
            ["Leave Type", "Annual Entitlement", "Max Carry Forward", "Advance Notice"],
            ["Earned Leave (EL)", "18 days", "12 days", "7 working days"],
            ["Sick / Wellness Leave", "10 days", "0 days", "Same day before 10:00 AM"],
            ["Casual Leave (CL)", "6 days", "0 days", "2 working days"],
            ["Parental Leave (Primary)", "180 calendar days", "N/A", "30 calendar days"],
        ],
        colWidths=[1.8 * inch, 1.5 * inch, 1.4 * inch, 1.8 * inch],
    )
    leave_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f4c81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(leave_table)
    story.append(PageBreak())

    story.extend(
        [
            Paragraph("3. Home Office and Expense Reimbursement", h1),
            Spacer(1, 8),
            Paragraph(
                "All full-time employees qualify for a one-time home office setup stipend and recurring broadband "
                "reimbursement. Receipts must be submitted via the Finance Portal within 15 calendar days of purchase. "
                "Claims exceeding INR 25,000 require written VP approval prior to purchase.",
                body,
            ),
            Spacer(1, 8),
        ]
    )

    exp_table = Table(
        [
            ["Expense Category", "Limit", "Frequency", "Approval Required"],
            ["Home Office Desk & Chair", "INR 18,000", "One-time", "Reporting Manager"],
            ["Broadband Internet", "INR 1,500", "Monthly", "Auto-approved with bill"],
            ["Learning & Certification", "INR 30,000", "Annual", "Department Head"],
            ["Domestic Client Travel", "INR 6,500 / night", "Per trip", "Reporting Manager"],
        ],
        colWidths=[2.0 * inch, 1.4 * inch, 1.2 * inch, 1.9 * inch],
    )
    exp_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f4c81")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(exp_table)
    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "Note: International relocation stipends and cryptocurrency reimbursements are not covered under this policy. "
            "Policy version 2026.2 effective 01 April 2026.",
            body,
        )
    )
    doc.build(story)


def generate_docx(path: Path) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("Platform RAG & MCP Technical Specification", level=1)
    doc.add_paragraph(
        "This specification defines the ingestion pipeline, hybrid retrieval engine, API contracts, "
        "and Model Context Protocol (MCP) integration for the Tekdi internal knowledge assistant. "
        "The backend runs on Python 3.10+ with FastAPI on port 8000 and exposes Streamable HTTP MCP at /mcp."
    )

    doc.add_heading("Chunking and Indexing Defaults", level=2)
    doc.add_paragraph(
        "Documents are parsed into headings, paragraphs, and Markdown tables. Structure-aware chunking uses "
        "chunk_size=800 characters with chunk_overlap=140 characters (~17.5%) and preserves tables intact up to "
        "1800 characters. Duplicate uploads are detected via SHA-256 content hashes and skipped automatically."
    )

    doc.add_heading("Hybrid Retrieval Parameters", level=2)
    tbl = doc.add_table(rows=5, cols=3)
    tbl.style = "Table Grid"
    rows = [
        ("Parameter", "Default Value", "Purpose"),
        ("rrf_k", "60", "Reciprocal Rank Fusion smoothing constant"),
        ("dense_weight / bm25_weight", "0.55 / 0.45", "Relative rank fusion weighting"),
        ("candidate_pool_size", "20", "Depth per retriever before fusion & reranking"),
        ("min_evidence_score", "0.16", "Refusal threshold preventing hallucinated answers"),
    ]
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            tbl.cell(r_idx, c_idx).text = val

    doc.add_page_break()
    doc.add_heading("REST Endpoints and Rate Limits", level=2)
    doc.add_paragraph(
        "Public REST endpoints under /api require no key in local dev mode, while MCP Streamable HTTP and "
        "the ingest_document tool strictly enforce Bearer token authentication via MCP_AUTH_TOKEN. "
        "Latency targets are TTFT under 2 seconds and p95 full answer under 8 seconds on a 1,000-page corpus."
    )

    ep_tbl = doc.add_table(rows=5, cols=4)
    ep_tbl.style = "Table Grid"
    ep_rows = [
        ("Endpoint", "Method", "Auth", "Rate Limit"),
        ("/api/chat/stream", "POST (SSE)", "Session", "30 req/min"),
        ("/api/search", "POST", "Session", "60 req/min"),
        ("/api/ingest", "POST (multipart)", "Admin", "10 files/min"),
        ("/mcp", "POST (JSON-RPC)", "Bearer Token", "120 req/min"),
    ]
    for r_idx, row in enumerate(ep_rows):
        for c_idx, val in enumerate(row):
            ep_tbl.cell(r_idx, c_idx).text = val

    doc.add_paragraph(
        "Error responses follow standard HTTP codes: 400 for malformed input or unsupported file format, "
        "401 for missing or invalid MCP_AUTH_TOKEN, and 404 when a collection or document ID does not exist."
    )
    doc.save(str(path))


def generate_md(path: Path) -> None:
    content = """# Security & Incident Response Playbook

## 1. Authentication and Access Control
All production systems require phishing-resistant Multi-Factor Authentication (MFA). Passwords must be at least 14 characters long, stored only in the approved password manager, and never committed to Git repositories. Service accounts use short-lived OIDC tokens rotated every 24 hours.

## 2. Incident Severity SLA Table

| Severity | Definition | Initial Ack SLA | Resolution Target | Escalation Owner |
| --- | --- | --- | --- | --- |
| P1 (Critical) | Active data breach or total production outage | 15 minutes | 4 hours | CISO & VP Engineering |
| P2 (High) | Partial outage or degraded authentication | 30 minutes | 12 hours | On-Call SRE Lead |
| P3 (Medium) | Non-critical bug or single-team tool failure | 4 business hours | 3 business days | Service Owner |
| P4 (Low) | Cosmetic issue or documentation gap | 2 business days | Next sprint | Product Backlog |

## 3. Data Breach Notification
Any confirmed personal data breach involving EU or Indian customer records must be escalated to the Data Protection Officer (DPO) within 2 hours of discovery. Regulatory notification for GDPR incidents must be filed within 72 hours.

## 4. Log Retention and Auditability
Structured JSON application logs and RAG query traces (excluding raw secrets) are retained for 90 days in hot storage and 365 days in immutable cold archive.
"""
    path.write_text(content, encoding="utf-8")


def generate_html(path: Path) -> None:
    content = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Q1-Q2 2026 Knowledge Platform Roadmap</title></head>
<body>
  <h1>Q1–Q2 2026 Knowledge Platform Roadmap</h1>
  <p>Executive brief summarizing priorities, budget allocation, milestones, and key risks for the Internal AI Knowledge Assistant program.</p>

  <h2>Strategic Objectives</h2>
  <ul>
    <li>Cut average internal policy lookup time from 18 minutes to under 2 minutes by Q2 2026.</li>
    <li>Achieve at least 90% citation accuracy and 95% refusal precision on out-of-scope questions.</li>
    <li>Onboard 4 engineering squads to Claude Desktop / Cursor MCP integration by May 15, 2026.</li>
  </ul>

  <h2>Quarterly Milestones and Budget</h2>
  <table>
    <thead>
      <tr><th>Milestone</th><th>Target Date</th><th>Owner</th><th>Approved Budget</th><th>Status</th></tr>
    </thead>
    <tbody>
      <tr><td>Hybrid RAG Ingestion MVP</td><td>2026-02-15</td><td>AI Platform Team</td><td>USD 12,000</td><td>Completed</td></tr>
      <tr><td>Skills Hot-Reload Framework</td><td>2026-03-31</td><td>Applied AI Lead</td><td>USD 8,500</td><td>In Progress</td></tr>
      <tr><td>MCP Server Rollout (stdio + HTTP)</td><td>2026-05-15</td><td>Developer Experience</td><td>USD 14,000</td><td>Planned</td></tr>
      <tr><td>1,000-Page Load &amp; Security Audit</td><td>2026-06-20</td><td>SRE &amp; Security</td><td>USD 10,500</td><td>Planned</td></tr>
    </tbody>
  </table>

  <h2>Key Risks and Mitigations</h2>
  <p>Primary program risks include LLM API cost spikes (mitigated via per-query cost logging and local Ollama fallback), stale document indexes (mitigated by incremental SHA-256 updates), and hallucination on unindexed HR exceptions (mitigated by a calibrated 0.16 rerank refusal gate). Total approved H1 budget is USD 45,000.</p>
</body>
</html>
"""
    path.write_text(content, encoding="utf-8")


def generate_txt(path: Path) -> None:
    content = """EMPLOYEE ONBOARDING FAQ

1. Laptop and Equipment Allocation
New engineers receive a laptop, 27-inch external monitor, USB-C dock, and noise-cancelling headset during Week 1. Hardware replacement requests are eligible after 36 months of active service.

2. VPN and Git Repository Access
VPN certificates are provisioned through Okta within 24 hours of onboarding completion. Submit a ticket to #it-helpdesk if your GitHub organization invitation expires.

3. IT Helpdesk Hours
The IT Helpdesk operates Monday through Friday from 9:00 AM to 7:00 PM IST. For urgent P1 security lockouts after hours, call the emergency on-call rotation listed in the Security Playbook.

4. Probation Review Timeline
Full-time hires undergo a structured 90-day probation review covering technical delivery, documentation quality, and team collaboration. Mentors submit midpoint feedback at Day 45.
"""
    path.write_text(content, encoding="utf-8")


def main() -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    generate_pdf(BASE / "hr_remote_policy.pdf")
    generate_docx(BASE / "platform_api_spec.docx")
    generate_md(BASE / "security_incident_playbook.md")
    generate_html(BASE / "release_roadmap_q1.html")
    generate_txt(BASE / "onboarding_faq.txt")
    print(f"Generated 5 multi-format sample documents in {BASE}")


if __name__ == "__main__":
    main()
