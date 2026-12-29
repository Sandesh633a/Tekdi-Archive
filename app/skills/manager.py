"""Skills manager loading SKILL.md folders with YAML frontmatter, hot reload, and auto-selection."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from app.models import SkillInfo
from app.retrieval.embeddings import tokenize


def parse_skill_markdown(skill_dir: Path) -> Optional[SkillInfo]:
    """Parse `<skill_dir>/SKILL.md` with YAML frontmatter + optional reference files."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return None

    raw = skill_md.read_text(encoding="utf-8", errors="replace")
    frontmatter: dict = {}
    body = raw

    match = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n?(.*)$", raw, flags=re.DOTALL)
    if match:
        try:
            frontmatter = yaml.safe_load(match.group(1)) or {}
        except yaml.YAMLError:
            frontmatter = {}
        body = match.group(2).strip()

    name = str(frontmatter.get("name") or skill_dir.name).strip()
    description = str(frontmatter.get("description") or "").strip()
    system_prompt = str(frontmatter.get("system_prompt") or "").strip()
    output_format = str(frontmatter.get("output_format") or "").strip()
    retrieval = frontmatter.get("retrieval") if isinstance(frontmatter.get("retrieval"), dict) else {}
    keywords = [str(k).lower().strip() for k in (frontmatter.get("keywords") or []) if str(k).strip()]

    refs: List[str] = []
    ref_dir = skill_dir / "references"
    if ref_dir.exists() and ref_dir.is_dir():
        for rf in sorted(ref_dir.iterdir()):
            if rf.is_file():
                refs.append(rf.name)

    return SkillInfo(
        name=name,
        description=description,
        system_prompt=system_prompt,
        output_format=output_format,
        retrieval=retrieval,
        keywords=keywords,
        instructions=body,
        references=refs,
        path=str(skill_dir),
        last_modified=skill_md.stat().st_mtime,
    )


class SkillManager:
    """Thread-safe skill registry supporting zero-restart hot reload and query matching."""

    def __init__(self, skills_dir: Path, hot_reload: bool = True, auto_select_threshold: float = 0.14):
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self.hot_reload = hot_reload
        self.auto_select_threshold = auto_select_threshold
        self._lock = threading.RLock()
        self._skills: Dict[str, SkillInfo] = {}
        self._dir_snapshot: Dict[str, tuple[int, int]] = {}
        self.reload()

    def _compute_snapshot(self) -> Dict[str, tuple[int, int]]:
        snap: Dict[str, tuple[int, int]] = {}
        if not self.skills_dir.exists():
            return snap
        for entry in sorted(self.skills_dir.iterdir()):
            if entry.is_dir():
                sm = entry / "SKILL.md"
                if sm.exists():
                    st = sm.stat()
                    snap[str(sm)] = (st.st_mtime_ns, st.st_size)
                ref_dir = entry / "references"
                if ref_dir.exists() and ref_dir.is_dir():
                    for rf in sorted(ref_dir.iterdir()):
                        if rf.is_file():
                            rst = rf.stat()
                            snap[str(rf)] = (rst.st_mtime_ns, rst.st_size)
        return snap

    def reload_if_changed(self) -> bool:
        if not self.hot_reload:
            return False
        current = self._compute_snapshot()
        with self._lock:
            if current != self._dir_snapshot:
                self.reload()
                return True
        return False

    def reload(self) -> Dict[str, SkillInfo]:
        loaded: Dict[str, SkillInfo] = {}
        if self.skills_dir.exists():
            for entry in sorted(self.skills_dir.iterdir()):
                if entry.is_dir():
                    info = parse_skill_markdown(entry)
                    if info:
                        loaded[info.name] = info
        snap = self._compute_snapshot()
        with self._lock:
            self._skills = loaded
            self._dir_snapshot = snap
        return loaded

    def list_skills(self) -> List[SkillInfo]:
        self.reload_if_changed()
        with self._lock:
            return list(self._skills.values())

    def get_skill(self, name: str) -> Optional[SkillInfo]:
        self.reload_if_changed()
        with self._lock:
            return self._skills.get(name)

    def select_skill(self, question: str, requested: Optional[str] = "auto") -> Tuple[Optional[SkillInfo], str]:
        """Select a skill explicitly by name, or auto-match question against descriptions/keywords."""
        self.reload_if_changed()
        with self._lock:
            if requested and requested.lower() not in {"auto", "none", ""}:
                chosen = self._skills.get(requested)
                if chosen:
                    return chosen, f"explicitly selected '{chosen.name}'"
                raise ValueError(f"Unknown skill '{requested}'. Available: {sorted(self._skills.keys())}")

            if requested and requested.lower() == "none":
                return None, "disabled by user"

            if not self._skills:
                return None, "no skills installed"

            q_lower = question.lower()
            q_tokens = set(tokenize(question))

            best_skill: Optional[SkillInfo] = None
            best_score = 0.0
            best_hits: List[str] = []

            for skill in self._skills.values():
                desc_tokens = set(tokenize(skill.description))
                kw_hits = [kw for kw in skill.keywords if kw in q_lower]
                desc_overlap = len(q_tokens & desc_tokens) / max(1, min(len(q_tokens), 6))
                kw_score = min(0.75, 0.25 * len(kw_hits))
                total = min(1.0, kw_score + 0.45 * desc_overlap)
                if total > best_score:
                    best_score = total
                    best_skill = skill
                    best_hits = kw_hits[:4]

            if best_skill and best_score >= self.auto_select_threshold:
                detail = f"keywords {best_hits}" if best_hits else "description match"
                return best_skill, f"auto-selected '{best_skill.name}' ({detail}, score={best_score:.2f})"

            return None, f"default grounded mode (top skill score={best_score:.2f} < {self.auto_select_threshold})"
