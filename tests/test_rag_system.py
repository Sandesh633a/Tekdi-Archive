"""Comprehensive unit and integration tests for chunking, ingestion, retrieval, skills, MCP, and API.

Runs with both `python -m unittest discover -s tests -v` and `pytest -v`.
"""

from __future__ import annotations

import base64
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.config import IngestionConfig, load_settings
from app.container import build_container
from app.ingestion.chunker import chunk_document
from app.ingestion.parsers import parse_document
from app.mcp_server.server import RAGMCPServer
from app.models import AskRequest, ChatMessage, MetadataFilters
from app.retrieval.bm25 import BM25Index
from app.retrieval.query_rewriter import rewrite_query


class TestRAGAssistant(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.settings = load_settings()
        self.settings.app.db_path = str(self.tmp_path / "test.db")
        self.settings.mcp_auth_token = "test-secret-token"
        # Copy skills into temp dir for safe hot-reload mutation test
        skills_dir = self.tmp_path / "skills"
        skills_dir.mkdir()
        src_skills = Path(__file__).resolve().parent.parent / "skills"
        for child in src_skills.iterdir():
            if child.is_dir():
                dst = skills_dir / child.name
                dst.mkdir()
                (dst / "SKILL.md").write_text((child / "SKILL.md").read_text(encoding="utf-8"), encoding="utf-8")
        self.settings.app.skills_dir = str(skills_dir)
        self.container = build_container(self.settings)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_structure_aware_chunking_and_table_preservation(self) -> None:
        md_file = self.tmp_path / "sample.md"
        md_file.write_text(
            "# Leave Policy\n\nEmployees receive paid leave every year.\n\n"
            "## Allowance Table\n\n"
            "| Type | Days | Carry Forward |\n| --- | --- | --- |\n"
            "| Earned | 18 | 12 |\n| Sick | 10 | 0 |\n\n"
            "# Engineering\n\n" + ("FastAPI handles async requests cleanly. " * 25),
            encoding="utf-8",
        )
        parsed = parse_document(md_file)
        cfg = IngestionConfig(chunk_size=300, chunk_overlap=50, respect_headings=True, preserve_tables=True)
        chunks = chunk_document(parsed, doc_id="d1", collection="hr", ingest_date="2026-12-26", cfg=cfg)

        self.assertGreaterEqual(len(chunks), 3)
        table_chunks = [c for c in chunks if c.has_table]
        self.assertEqual(len(table_chunks), 1)
        self.assertIn("| Earned | 18 | 12 |", table_chunks[0].content)
        self.assertIn("Allowance Table", table_chunks[0].section_heading)
        eng_chunks = [c for c in chunks if "Engineering" in c.section_heading]
        self.assertGreaterEqual(len(eng_chunks), 2)

    def test_incremental_indexing_dedup_update_delete(self) -> None:
        doc_path = self.tmp_path / "policy.txt"
        doc_path.write_text("Remote Work Policy\nEmployees may work remotely 3 days per week.", encoding="utf-8")

        r1 = self.container.ingestion.ingest_file(doc_path, collection="policies")
        self.assertEqual(r1.status, "indexed")
        self.assertEqual(len(self.container.db.list_documents("policies")), 1)

        # Duplicate exact bytes should be skipped
        r_dup = self.container.ingestion.ingest_file(doc_path, collection="policies")
        self.assertEqual(r_dup.status, "skipped_duplicate")
        self.assertEqual(r_dup.doc_id, r1.doc_id)

        # Updating same source filename updates in place without duplicating doc rows
        doc_path.write_text("Remote Work Policy\nEmployees may work remotely 4 days per week after probation.", encoding="utf-8")
        r_upd = self.container.ingestion.ingest_file(doc_path, collection="policies")
        self.assertEqual(r_upd.status, "updated")
        self.assertEqual(r_upd.doc_id, r1.doc_id)
        self.assertEqual(len(self.container.db.list_documents("policies")), 1)

        hits = self.container.retriever.search("how many days remotely", collection="policies", top_k=2)
        self.assertTrue(any("4 days" in h.content for h in hits))

        # Delete removes doc and chunks cleanly
        deleted = self.container.ingestion.delete_document(r1.doc_id)
        self.assertIsNotNone(deleted)
        self.assertEqual(len(self.container.db.list_documents("policies")), 0)
        self.assertEqual(self.container.retriever.search("remotely", collection="policies", top_k=2), [])

    def test_bm25_hybrid_rrf_and_filters(self) -> None:
        bm25 = BM25Index(["broadband internet reimbursement limit INR 1500", "kubernetes pod restart policy"])
        res = bm25.top_k("broadband INR 1500", k=2)
        self.assertEqual(res[0][0], 0)

        f1 = self.tmp_path / "hr.md"
        f1.write_text("# HR\nMonthly broadband reimbursement is INR 1,500 with invoice.", encoding="utf-8")
        f2 = self.tmp_path / "eng.md"
        f2.write_text("# API\nThe /mcp endpoint enforces Bearer auth and 120 req/min rate limit.", encoding="utf-8")

        self.container.ingestion.ingest_file(f1, collection="policies", ingest_date="2026-01-10")
        self.container.ingestion.ingest_file(f2, collection="engineering", ingest_date="2026-06-15")

        # Collection filter
        pol_hits = self.container.retriever.search("broadband Bearer auth", collection="policies", top_k=5)
        self.assertTrue(all(h.collection == "policies" for h in pol_hits))

        # Date filter
        date_hits = self.container.retriever.search(
            "rate limit", collection="all", top_k=5, filters=MetadataFilters(date_from="2026-05-01")
        )
        self.assertTrue(len(date_hits) >= 1 and date_hits[0].source_file == "eng.md")

        # All three ablation modes execute cleanly
        for mode in ("dense", "hybrid", "hybrid_rerank"):
            m_hits = self.container.retriever.search("broadband INR 1500", collection="policies", top_k=3, mode=mode)
            self.assertGreaterEqual(len(m_hits), 1)

    def test_query_rewriting_followup(self) -> None:
        hist = [ChatMessage(role="user", content="What is the broadband reimbursement policy?")]
        rewritten = rewrite_query("What is the limit for that?", hist)
        self.assertIn("broadband", rewritten.lower())
        self.assertIn("reimbursement", rewritten.lower())

    def test_skills_autoselect_and_hot_reload(self) -> None:
        s1, reason1 = self.container.skills.select_skill("What is our P1 incident SLA and leave policy?", "auto")
        self.assertIsNotNone(s1)
        self.assertEqual(s1.name, "policy-qa")
        self.assertIn("auto-selected", reason1)

        s2, _ = self.container.skills.select_skill("Explain the /mcp endpoint auth schema and rrf_k parameter", "auto")
        self.assertIsNotNone(s2)
        self.assertEqual(s2.name, "tech-spec-explainer")

        # Hot reload: add a brand-new skill folder without restarting SkillManager
        new_dir = self.tmp_path / "skills" / "finance-auditor"
        new_dir.mkdir()
        time.sleep(0.05)
        (new_dir / "SKILL.md").write_text(
            "---\nname: finance-auditor\ndescription: Audit invoices, taxes, and purchase orders.\nkeywords:\n  - invoice\n  - gst\n  - audit\n---\n# Finance Auditor\nVerify tax codes strictly.\n",
            encoding="utf-8",
        )
        names = [s.name for s in self.container.skills.list_skills()]
        self.assertIn("finance-auditor", names)

    def test_refusal_on_missing_evidence(self) -> None:
        f = self.tmp_path / "hr.txt"
        f.write_text("Leave Policy\nEarned leave is 18 days per year.", encoding="utf-8")
        self.container.ingestion.ingest_file(f, collection="policies")

        ok = self.container.rag.ask(AskRequest(question="How many days of earned leave per year?", collection="policies"))
        self.assertFalse(ok.refused)
        self.assertIn("hr.txt", ok.answer)

        ref = self.container.rag.ask(AskRequest(question="What is the Martian rocket fuel budget?", collection="policies"))
        self.assertTrue(ref.refused)
        self.assertIn("Not found in the documents", ref.answer)

    def test_mcp_server_tools_prompts_resources_and_auth(self) -> None:
        mcp = RAGMCPServer(self.container)
        init_res = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init_res["result"]["serverInfo"]["name"], self.settings.mcp.server_name)

        # Unauthenticated ingest_document must fail
        unauth = mcp.call_tool(
            "ingest_document",
            {"filename": "secret.txt", "content_base64": base64.b64encode(b"Secret policy data for auth test").decode()},
            authenticated=False,
        )
        self.assertTrue(unauth["isError"])
        self.assertIn("UNAUTHORIZED", unauth["content"][0]["text"])

        # Authenticated ingest_document succeeds
        auth = mcp.call_tool(
            "ingest_document",
            {
                "collection": "mcp_col",
                "filename": "sla.md",
                "content_base64": base64.b64encode(b"# SLA\nP1 critical outage acknowledgement SLA is 15 minutes.").decode(),
                "auth_token": "test-secret-token",
            },
            authenticated=False,
        )
        self.assertFalse(auth["isError"])

        cols = mcp.call_tool("list_collections", {})
        self.assertFalse(cols["isError"])
        self.assertIn("mcp_col", [c["name"] for c in cols["structuredContent"]["collections"]])

        search = mcp.call_tool("search_documents", {"query": "P1 acknowledgement SLA", "collection": "mcp_col"})
        self.assertFalse(search["isError"])
        self.assertGreaterEqual(search["structuredContent"]["count"], 1)

        ask_res = mcp.call_tool("ask", {"question": "What is the P1 SLA?", "collection": "mcp_col", "skill": "policy-qa"})
        self.assertFalse(ask_res["isError"])
        self.assertIn("15 minutes", ask_res["structuredContent"]["answer"])

        prompts = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "prompts/list"})
        self.assertGreaterEqual(len(prompts["result"]["prompts"]), 3)

        resources = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
        self.assertGreaterEqual(len(resources["result"]["resources"]), 1)
        uri = resources["result"]["resources"][0]["uri"]
        read_res = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": uri}})
        self.assertIn("15 minutes", read_res["result"]["contents"][0]["text"])

    def test_fastapi_endpoints_and_mcp_http_auth(self) -> None:
        app = create_app(self.container)
        client = TestClient(app)

        h = client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertEqual(h.json()["status"], "ok")

        # Upload TXT via REST
        up = client.post(
            "/api/ingest",
            data={"collection": "api_col"},
            files={"file": ("faq.txt", b"Helpdesk Hours\nIT Helpdesk operates 9:00 AM to 7:00 PM IST.", "text/plain")},
        )
        self.assertEqual(up.status_code, 200)
        self.assertEqual(up.json()["status"], "indexed")

        # Streaming SSE chat
        stream = client.post(
            "/api/chat/stream",
            json={"question": "What are IT Helpdesk hours?", "collection": "api_col"},
        )
        self.assertEqual(stream.status_code, 200)
        self.assertIn("event: meta", stream.text)
        self.assertIn("event: done", stream.text)
        self.assertIn("9:00 AM", stream.text)

        # Feedback persistence
        ask_data = client.post("/api/ask", json={"question": "What are IT Helpdesk hours?", "collection": "api_col"}).json()
        fb = client.post("/api/feedback", json={"trace_id": ask_data["trace_id"], "rating": "up", "question": "Helpdesk hours"})
        self.assertEqual(fb.status_code, 200)
        self.assertEqual(client.get("/api/feedback").json()["summary"]["thumbs_up"], 1)

        # MCP HTTP requires Bearer token
        unauth_mcp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(unauth_mcp.status_code, 401)
        auth_mcp = client.post(
            "/mcp",
            headers={"Authorization": "Bearer test-secret-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        self.assertEqual(auth_mcp.status_code, 200)
        self.assertEqual(len(auth_mcp.json()["result"]["tools"]), 5)

        # Trace detail, feedback export, streaming ingest, GET/DELETE /mcp, and batch JSON-RPC
        tr_res = client.get(f"/api/traces/{ask_data['trace_id']}")
        self.assertEqual(tr_res.status_code, 200)
        self.assertEqual(tr_res.json()["trace"]["trace_id"], ask_data["trace_id"])

        exp_res = client.get("/api/feedback/export")
        self.assertEqual(exp_res.status_code, 200)
        self.assertEqual(exp_res.json()["count"], 1)

        stream_ing = client.post(
            "/api/ingest/stream",
            data={"collection": "api_col"},
            files={"file": ("extra.md", b"# Extra\nStreamed upload content for verification.", "text/markdown")},
        )
        self.assertEqual(stream_ing.status_code, 200)
        self.assertIn("event: done", stream_ing.text)

        self.assertEqual(client.get("/mcp").status_code, 200)
        self.assertEqual(client.delete("/mcp").status_code, 200)

        batch_mcp = client.post(
            "/mcp",
            headers={"Authorization": "Bearer test-secret-token"},
            json=[
                {"jsonrpc": "2.0", "id": 10, "method": "ping"},
                {"jsonrpc": "2.0", "id": 11, "method": "tools/list"},
            ],
        )
        self.assertEqual(batch_mcp.status_code, 200)
        self.assertEqual(len(batch_mcp.json()), 2)

        # Empty file rejected cleanly on streaming ingest
        empty_ing = client.post(
            "/api/ingest/stream",
            data={"collection": "api_col"},
            files={"file": ("empty.txt", b"", "text/plain")},
        )
        self.assertEqual(empty_ing.status_code, 400)

    def test_multiformat_corpus_parsing_and_pdf_reading_order(self) -> None:
        corpus = Path(__file__).resolve().parent.parent / "sample_data" / "corpus"
        pdf_doc = parse_document(corpus / "hr_remote_policy.pdf")
        self.assertEqual(len(pdf_doc.pages), 2)
        p1_types = [b.block_type for b in pdf_doc.pages[0].blocks]
        # Heading must appear before table on page 1 (true reading order)
        self.assertIn("table", p1_types)
        self.assertIn("heading", p1_types)
        self.assertLess(p1_types.index("heading"), p1_types.index("table"))

        docx_doc = parse_document(corpus / "platform_api_spec.docx")
        self.assertTrue(any(b.block_type == "table" for p in docx_doc.pages for b in p.blocks))

        html_doc = parse_document(corpus / "release_roadmap_q1.html")
        self.assertTrue(any(b.block_type == "table" for p in html_doc.pages for b in p.blocks))

    def test_ellipsis_rewrite_and_skill_collection_precedence(self) -> None:
        hist = [ChatMessage(role="user", content="What is the Earned Leave entitlement?")]
        rewritten = rewrite_query("And the carry forward?", hist)
        self.assertIn("earned", rewritten.lower())
        self.assertIn("leave", rewritten.lower())

        # Custom skill with explicit collection + output_format headings
        custom_dir = self.tmp_path / "skills" / "eng-brief"
        custom_dir.mkdir()
        (custom_dir / "SKILL.md").write_text(
            "---\n"
            "name: eng-brief\n"
            "description: Brief engineering specs.\n"
            "retrieval:\n"
            "  collection: eng_only\n"
            "  top_k: 3\n"
            "output_format: |\n"
            "  - **Engineering Summary**\n"
            "  - **Key Parameters**\n"
            "---\n# Eng Brief\nSummarize parameters.\n",
            encoding="utf-8",
        )
        f_eng = self.tmp_path / "spec.md"
        f_eng.write_text("# Spec\nDefault worker pool size is 16 threads. Retry backoff is 250 ms.", encoding="utf-8")
        f_hr = self.tmp_path / "hr.md"
        f_hr.write_text("# HR\nDefault worker vacation pool is 20 days.", encoding="utf-8")
        self.container.ingestion.ingest_file(f_eng, collection="eng_only")
        self.container.ingestion.ingest_file(f_hr, collection="hr_only")

        # When request passes collection='all', skill's pinned collection 'eng_only' should apply
        res = self.container.rag.ask(
            AskRequest(
                question="What is the default worker pool size?",
                collection="all",
                skill="eng-brief",
            )
        )
        self.assertFalse(res.refused)
        self.assertEqual(res.collection, "eng_only")
        self.assertIn("### Engineering Summary", res.answer)
        self.assertIn("16 threads", res.answer)

    def test_conversational_query_does_not_falsely_refuse(self) -> None:
        f = self.tmp_path / "sla.md"
        f.write_text("# Incident SLA\nP1 critical incident acknowledgement SLA is 15 minutes.", encoding="utf-8")
        self.container.ingestion.ingest_file(f, collection="policies")

        res = self.container.rag.ask(
            AskRequest(
                question="Please explain the P1 critical incident acknowledgement SLA",
                collection="policies",
                skill="auto",
            )
        )
        self.assertFalse(res.refused)
        self.assertIn("15 minutes", res.answer)


if __name__ == "__main__":
    unittest.main()
