"""Swappable LLM provider layer: local_extractive, OpenAI, Anthropic, Gemini, Ollama."""

from __future__ import annotations

import re
from typing import Iterator, List, Optional, Tuple

import httpx

from app.config import Settings
from app.models import RetrievedChunk, SkillInfo
from app.retrieval.embeddings import tokenize


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _split_sentences(text: str) -> List[str]:
    clean = re.sub(r"^\[[^\]]+\]\s*\n?", "", text.strip())
    # Preserve table blocks intact instead of breaking pipes mid-row
    if "\n|" in clean or clean.startswith("|"):
        parts = []
        buf = []
        for ln in clean.splitlines():
            if ln.strip().startswith("|"):
                buf.append(ln.strip())
            else:
                if buf:
                    parts.append("\n".join(buf))
                    buf = []
                if ln.strip():
                    parts.append(ln.strip())
        if buf:
            parts.append("\n".join(buf))
        return parts
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", clean) if len(s.strip()) > 12]


class LocalExtractiveLLM:
    """Zero-key, strictly grounded extractive synthesizer that respects skill formats.

    Selects the highest-evidence sentences/tables directly from retrieved chunks,
    attaches inline [source_file, p.X] citations verbatim, and formats output to
    match the active skill (policy-qa, tech-spec-explainer, executive-summariser, etc.).
    """

    def generate(
        self,
        question: str,
        chunks: List[RetrievedChunk],
        skill: Optional[SkillInfo],
    ) -> str:
        q_tokens = set(tokenize(question))
        scored_items: List[Tuple[float, str, RetrievedChunk]] = []

        for rank, ch in enumerate(chunks):
            for s in _split_sentences(ch.content):
                s_tokens = set(tokenize(s))
                overlap = len(q_tokens & s_tokens) / max(1, len(q_tokens))
                is_table = s.startswith("|")
                # Only boost tables/digits when the sentence/table actually matches query terms
                table_boost = (
                    0.14
                    if (is_table and overlap > 0 and any(w in question.lower() for w in ["limit", "table", "sla", "rate", "cost", "budget", "day", "timeout", "tier", "code", "default", "compare", "port"]))
                    else 0.0
                )
                digit_boost = (
                    0.08
                    if (overlap > 0 and re.search(r"\d", s) and any(w in question.lower() for w in ["how many", "much", "limit", "max", "min", "when", "sla", "days", "hours", "port", "timeout", "default"]))
                    else 0.0
                )
                score = 0.55 * overlap + 0.30 * ch.final_score + table_boost + digit_boost - 0.03 * rank
                if (overlap > 0 and score > 0.12) or (rank == 0 and ch.final_score >= 0.20):
                    scored_items.append((score, overlap, s, ch))

        # Deduplicate near-identical sentences and drop zero-overlap noise once grounded matches exist
        scored_items.sort(key=lambda x: x[0], reverse=True)
        has_overlap = any(ov > 0 for _, ov, _, _ in scored_items)
        selected: List[Tuple[str, RetrievedChunk]] = []
        seen = set()
        for _, ov, sent, ch in scored_items:
            if has_overlap and ov == 0:
                continue
            key = re.sub(r"\W+", "", sent.lower())[:70]
            if key in seen:
                continue
            seen.add(key)
            selected.append((sent, ch))
            if len(selected) >= 5:
                break

        if not selected:
            first = chunks[0]
            selected.append((first.content[:320].strip(), first))

        unique_sources = []
        seen_src = set()
        for _, ch in selected:
            if ch.citation not in seen_src:
                seen_src.add(ch.citation)
                unique_sources.append(f"- {ch.citation} — *{ch.section_heading}*")

        skill_name = skill.name if skill else "default"

        if skill_name == "policy-qa":
            lead_txt, lead_ch = selected[0]
            lines = [
                "### Direct Policy Answer",
                f"{lead_txt} {lead_ch.citation}",
                "",
                "### Key Rules & Thresholds",
            ]
            for txt, ch in selected[1:4]:
                if txt.startswith("|"):
                    lines.append(f"\n{txt}\n\nSource: {ch.citation}\n")
                else:
                    lines.append(f"- {txt} {ch.citation}")
            if len(selected) == 1:
                lines.append(f"- Refer to the cited clause above for the exact requirement. {lead_ch.citation}")
            lines.extend(["", "### Sources", *unique_sources])
            return "\n".join(lines)

        if skill_name == "tech-spec-explainer":
            lead_txt, lead_ch = selected[0]
            lines = [
                "### Overview",
                f"{lead_txt} {lead_ch.citation}",
                "",
                "### Technical Details",
            ]
            for txt, ch in selected[1:]:
                if txt.startswith("|"):
                    lines.append(f"\n{txt}\n\nSource: {ch.citation}\n")
                else:
                    lines.append(f"- **{ch.section_heading}:** {txt} {ch.citation}")
            lines.extend(["", "### Sources", *unique_sources])
            return "\n".join(lines)

        if skill_name == "executive-summariser":
            lead_txt, lead_ch = selected[0]
            lines = [
                "### Bottom Line",
                f"{lead_txt} {lead_ch.citation}" if not lead_txt.startswith("|") else f"\n{lead_txt}\n\nSource: {lead_ch.citation}",
                "",
                "### Key Takeaways",
            ]
            for txt, ch in selected[1:4]:
                if txt.startswith("|"):
                    lines.append(f"\n{txt}\n\nSource: {ch.citation}\n")
                else:
                    clean_line = txt.replace("\n", " ")[:240]
                    lines.append(f"- **{ch.section_heading}:** {clean_line} {ch.citation}")
            lines.extend(["", "### Sources", *unique_sources])
            return "\n".join(lines)

        # Default / custom hot-reloaded skill format (honors headings declared in output_format)
        lines = []
        if skill:
            custom_headings = [
                m.group(1).strip()
                for m in re.finditer(r"\*\*([^*:\n]{3,42})\*\*", skill.output_format or "")
            ]
            if custom_headings:
                lead_txt, lead_ch = selected[0]
                lines.append(f"### {custom_headings[0]}")
                lines.append(f"{lead_txt} {lead_ch.citation}")
                lines.append("")
                if len(custom_headings) > 1:
                    lines.append(f"### {custom_headings[1]}")
                for txt, ch in selected[1:4]:
                    if txt.startswith("|"):
                        lines.append(f"\n{txt}\n\nSource: {ch.citation}\n")
                    else:
                        lines.append(f"- {txt} {ch.citation}")
                lines.extend(["", "### Sources", *unique_sources])
                return "\n".join(lines)
            lines.append(f"*Skill active: `{skill.name}`*")
            lines.append("")
        for txt, ch in selected[:4]:
            if txt.startswith("|"):
                lines.append(f"\n{txt}\n\nSource: {ch.citation}\n")
            else:
                lines.append(f"- {txt} {ch.citation}")
        lines.extend(["", "**Sources:** " + ", ".join(dict.fromkeys(c.citation for _, c in selected[:4]))])
        return "\n".join(lines)


class LLMClient:
    """Dispatches generation to the configured provider with streaming support."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.local_fallback = LocalExtractiveLLM()

    @property
    def active_provider(self) -> str:
        """Returns the provider that will actually execute (transparently flagging missing keys)."""
        p = self.settings.generation.provider.lower()
        if p == "openai" and not self.settings.openai_api_key:
            return "local_extractive"
        if p == "anthropic" and not self.settings.anthropic_api_key:
            return "local_extractive"
        if p == "gemini" and not self.settings.gemini_api_key:
            return "local_extractive"
        return p

    @property
    def configured_provider(self) -> str:
        return self.settings.generation.provider.lower()

    @property
    def active_model(self) -> str:
        p = self.active_provider
        if p == "openai":
            return self.settings.generation.openai_model
        if p == "anthropic":
            return self.settings.generation.anthropic_model
        if p == "gemini":
            return self.settings.generation.gemini_model
        if p == "ollama":
            return self.settings.generation.ollama_model
        return self.settings.generation.model

    def generate(
        self,
        question: str,
        system_prompt: str,
        user_prompt: str,
        chunks: List[RetrievedChunk],
        skill: Optional[SkillInfo],
    ) -> str:
        provider = self.active_provider
        if provider == "openai":
            return self._call_openai(system_prompt, user_prompt)
        if provider == "anthropic":
            return self._call_anthropic(system_prompt, user_prompt)
        if provider == "gemini":
            return self._call_gemini(system_prompt, user_prompt)
        if provider == "ollama":
            return self._call_ollama(system_prompt, user_prompt)
        return self.local_fallback.generate(question, chunks, skill)

    def generate_stream(
        self,
        question: str,
        system_prompt: str,
        user_prompt: str,
        chunks: List[RetrievedChunk],
        skill: Optional[SkillInfo],
    ) -> Iterator[str]:
        """True SSE/NDJSON streaming for OpenAI and Ollama; graceful fallback for others."""
        import json as _json

        provider = self.active_provider
        if provider == "openai":
            with httpx.stream(
                "POST",
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
                json={
                    "model": self.settings.generation.openai_model,
                    "temperature": self.settings.generation.temperature,
                    "max_tokens": self.settings.generation.max_tokens,
                    "stream": True,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=60.0,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    chunk = _json.loads(data_str)
                    delta = chunk["choices"][0].get("delta", {}).get("content")
                    if delta:
                        yield delta
            return

        if provider == "ollama":
            url = f"{self.settings.generation.ollama_base_url.rstrip('/')}/api/chat"
            with httpx.stream(
                "POST",
                url,
                json={
                    "model": self.settings.generation.ollama_model,
                    "stream": True,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "options": {"temperature": self.settings.generation.temperature},
                },
                timeout=90.0,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    chunk = _json.loads(line)
                    delta = chunk.get("message", {}).get("content")
                    if delta:
                        yield delta
            return

        full_text = self.generate(question, system_prompt, user_prompt, chunks, skill)
        yield from self.stream_tokens(full_text, chunk_words=3)

    def stream_tokens(self, full_text: str, chunk_words: int = 4) -> Iterator[str]:
        """Yield token chunks for responsive SSE streaming."""
        words = full_text.split(" ")
        for i in range(0, len(words), chunk_words):
            piece = " ".join(words[i : i + chunk_words])
            yield piece + (" " if i + chunk_words < len(words) else "")

    def _call_openai(self, system_prompt: str, user_prompt: str) -> str:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
            json={
                "model": self.settings.generation.openai_model,
                "temperature": self.settings.generation.temperature,
                "max_tokens": self.settings.generation.max_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()

    def _call_anthropic(self, system_prompt: str, user_prompt: str) -> str:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.settings.anthropic_api_key or "",
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": self.settings.generation.anthropic_model,
                "system": system_prompt,
                "max_tokens": self.settings.generation.max_tokens,
                "temperature": self.settings.generation.temperature,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        return resp.json()["content"][0]["text"].strip()

    def _call_gemini(self, system_prompt: str, user_prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.generation.gemini_model}:generateContent"
        )
        resp = httpx.post(
            url,
            params={"key": self.settings.gemini_api_key},
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": self.settings.generation.temperature,
                    "maxOutputTokens": self.settings.generation.max_tokens,
                },
            },
            timeout=45.0,
        )
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

    def _call_ollama(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.settings.generation.ollama_base_url.rstrip('/')}/api/chat"
        resp = httpx.post(
            url,
            json={
                "model": self.settings.generation.ollama_model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {"temperature": self.settings.generation.temperature},
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"].strip()
