"""One-command evaluation harness reporting retrieval, answer, latency, cost, and ablation metrics.

Usage:
  python -m app.eval.run_eval
  python -m app.eval.run_eval --questions sample_data/eval_questions.json --output data/eval_results.json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from app.config import BASE_DIR, load_settings
from app.container import build_container
from app.models import AskRequest, MetadataFilters
from app.retrieval.embeddings import tokenize


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(s[lo], 2)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 2)


def _check_correctness(answer: str, expected_facts: List[str]) -> float:
    if not expected_facts:
        return 1.0
    low = answer.lower()
    hits = sum(1 for fact in expected_facts if fact.lower() in low)
    return hits / len(expected_facts)


def _check_faithfulness(answer: str, retrieved_contents: List[str]) -> float:
    """Measure what share of content tokens/numbers in the answer appear in retrieved chunks."""
    if not retrieved_contents:
        return 0.0
    clean_ans = re.sub(r"\[[^\]]+,\s*p\.\d+\]", " ", answer)
    clean_ans = re.sub(r"(###|\*\*|Direct Policy Answer|Key Rules & Thresholds|Overview|Technical Details|Bottom Line|Key Takeaways|Sources|Source:)", " ", clean_ans, flags=re.IGNORECASE)
    ans_tokens = set(tokenize(clean_ans))
    if not ans_tokens:
        return 1.0
    ctx_tokens = set(tokenize(" ".join(retrieved_contents)))
    supported = len(ans_tokens & ctx_tokens)
    return round(supported / len(ans_tokens), 4)


def _check_citation_accuracy(answer: str, expected_sources: List[str], retrieved_sources: List[str]) -> float:
    found = re.findall(r"\[([^\]\n]+),\s*p\.\d+\]", answer)
    if not found:
        return 0.0
    valid_sources = set(retrieved_sources)
    valid_hits = sum(1 for f in found if f.strip() in valid_sources)
    expected_hit = 1.0 if (not expected_sources or any(es in found for es in expected_sources)) else 0.0
    return round(0.5 * (valid_hits / len(found)) + 0.5 * expected_hit, 4)


def ensure_sample_corpus_indexed(container, corpus_dir: Path) -> None:
    """Ingest sample docs into matching named collections if DB is empty."""
    if container.db.list_documents():
        return
    mapping = {
        "hr_remote_policy.pdf": "policies",
        "security_incident_playbook.md": "policies",
        "onboarding_faq.txt": "policies",
        "platform_api_spec.docx": "engineering",
        "release_roadmap_q1.html": "executive",
    }
    for path in sorted(corpus_dir.iterdir()):
        if path.is_file():
            col = mapping.get(path.name, "default")
            container.ingestion.ingest_file(path, collection=col)


def evaluate_mode(container, questions: List[Dict[str, Any]], mode: str, top_k: int = 5) -> Dict[str, Any]:
    answerable = [q for q in questions if q.get("answerable", True)]
    unanswerable = [q for q in questions if not q.get("answerable", True)]

    recalls: List[float] = []
    mrrs: List[float] = []
    correctness_scores: List[float] = []
    faithfulness_scores: List[float] = []
    citation_scores: List[float] = []
    latencies: List[float] = []
    ttfts: List[float] = []
    costs: List[float] = []
    details: List[Dict[str, Any]] = []

    false_refusals = 0
    for q in answerable:
        req = AskRequest(
            question=q["question"],
            collection=q.get("collection") or "all",
            skill=q.get("skill") or "auto",
            top_k=top_k,
            filters=MetadataFilters(collection=q.get("collection") or "all"),
            mode=mode,
        )
        res = container.rag.ask(req, persist_chat=False)
        latencies.append(res.latency_ms)
        ttfts.append(res.ttft_ms)
        costs.append(res.estimated_cost_usd)

        expected_sources = q.get("expected_sources", [])
        retrieved_sources = [c.source_file for c in res.retrieved_chunks]
        retrieved_set = set(retrieved_sources)

        hit = 1.0 if any(es in retrieved_set for es in expected_sources) else 0.0
        recalls.append(hit)

        rr = 0.0
        for rank, src in enumerate(retrieved_sources, start=1):
            if src in expected_sources:
                rr = 1.0 / rank
                break
        mrrs.append(rr)

        if res.refused:
            false_refusals += 1
            corr = 0.0
            faith = 1.0
            cit_acc = 0.0
        else:
            corr = _check_correctness(res.answer, q.get("expected_facts", []))
            faith = _check_faithfulness(res.answer, [c.content for c in res.retrieved_chunks])
            cit_acc = _check_citation_accuracy(res.answer, expected_sources, retrieved_sources)

        correctness_scores.append(corr)
        faithfulness_scores.append(faith)
        citation_scores.append(cit_acc)

        details.append(
            {
                "id": q.get("id"),
                "question": q["question"],
                "answerable": True,
                "expected_sources": expected_sources,
                "retrieved_top3": retrieved_sources[:3],
                "recall_at_k": hit,
                "rr": round(rr, 4),
                "correctness": round(corr, 4),
                "faithfulness": round(faith, 4),
                "citation_accuracy": round(cit_acc, 4),
                "refused": res.refused,
                "skill_used": res.skill_used,
                "latency_ms": res.latency_ms,
                "cost_usd": res.estimated_cost_usd,
            }
        )

    correct_refusals = 0
    for q in unanswerable:
        req = AskRequest(
            question=q["question"],
            collection=q.get("collection") or "all",
            skill="auto",
            top_k=top_k,
            filters=MetadataFilters(collection=q.get("collection") or "all"),
            mode=mode,
        )
        res = container.rag.ask(req, persist_chat=False)
        latencies.append(res.latency_ms)
        ttfts.append(res.ttft_ms)
        costs.append(res.estimated_cost_usd)
        if res.refused:
            correct_refusals += 1
        details.append(
            {
                "id": q.get("id"),
                "question": q["question"],
                "answerable": False,
                "refused": res.refused,
                "top_score": res.retrieved_chunks[0].final_score if res.retrieved_chunks else 0.0,
                "latency_ms": res.latency_ms,
                "cost_usd": res.estimated_cost_usd,
            }
        )

    refusal_rate = (correct_refusals / len(unanswerable)) if unanswerable else 1.0

    return {
        "mode": mode,
        "top_k": top_k,
        "num_answerable": len(answerable),
        "num_unanswerable": len(unanswerable),
        "recall_at_k": round(statistics.mean(recalls), 4) if recalls else 0.0,
        "mrr": round(statistics.mean(mrrs), 4) if mrrs else 0.0,
        "correctness": round(statistics.mean(correctness_scores), 4) if correctness_scores else 0.0,
        "faithfulness": round(statistics.mean(faithfulness_scores), 4) if faithfulness_scores else 0.0,
        "citation_accuracy": round(statistics.mean(citation_scores), 4) if citation_scores else 0.0,
        "refusal_rate": round(refusal_rate, 4),
        "false_refusal_rate": round(false_refusals / max(1, len(answerable)), 4),
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "ttft_p50_ms": _percentile(ttfts, 50),
        "avg_cost_usd": round(statistics.mean(costs), 6) if costs else 0.0,
        "details": details,
    }


def format_ablation_markdown(results: List[Dict[str, Any]]) -> str:
    header = (
        "| Mode | Recall@K | MRR | Correctness | Faithfulness | Citation Acc | Refusal Rate | p50 (ms) | p95 (ms) | Avg Cost ($) |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    rows = []
    for r in results:
        rows.append(
            f"| `{r['mode']}` | {r['recall_at_k']:.3f} | {r['mrr']:.3f} | {r['correctness']:.3f} | "
            f"{r['faithfulness']:.3f} | {r['citation_accuracy']:.3f} | {r['refusal_rate']:.3f} | "
            f"{r['latency_p50_ms']:.1f} | {r['latency_p95_ms']:.1f} | {r['avg_cost_usd']:.6f} |"
        )
    return "\n".join([header, *rows])


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RAG evaluation & ablation benchmark")
    parser.add_argument("--questions", default=str(BASE_DIR / "sample_data" / "eval_questions.json"))
    parser.add_argument("--corpus", default=str(BASE_DIR / "sample_data" / "corpus"))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output", default=str(BASE_DIR / "data" / "eval_results.json"))
    parser.add_argument("--use-live-db", action="store_true", help="Evaluate against the active app DB instead of a clean eval copy")
    args = parser.parse_args()

    q_path = Path(args.questions)
    questions = json.loads(q_path.read_text(encoding="utf-8"))
    corpus_dir = Path(args.corpus)

    settings = load_settings()
    if args.use_live_db:
        container = build_container(settings)
        ensure_sample_corpus_indexed(container, corpus_dir)
        ablation = [evaluate_mode(container, questions, m, top_k=args.top_k) for m in ["dense", "hybrid", "hybrid_rerank"]]
    else:
        with tempfile.TemporaryDirectory() as tmpdir:
            settings.app.db_path = str(Path(tmpdir) / "eval.db")
            container = build_container(settings)
            ensure_sample_corpus_indexed(container, corpus_dir)
            ablation = [evaluate_mode(container, questions, m, top_k=args.top_k) for m in ["dense", "hybrid", "hybrid_rerank"]]

    table_md = format_ablation_markdown(ablation)
    payload = {
        "question_set": str(q_path.name),
        "total_questions": len(questions),
        "top_k": args.top_k,
        "provider": settings.generation.provider,
        "embedding_provider": settings.retrieval.embedding_provider,
        "ablation": [{k: v for k, v in r.items() if k != "details"} for r in ablation],
        "full_results": ablation,
        "ablation_markdown": table_md,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Tekdi RAG Evaluation Ablation Table ===\n")
    print(table_md)
    print(f"\nSaved detailed results to {out_path}")


if __name__ == "__main__":
    main()
