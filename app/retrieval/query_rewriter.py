"""Follow-up query rewriting using conversation history."""

from __future__ import annotations

import re
from typing import List

from app.models import ChatMessage
from app.retrieval.embeddings import tokenize

ANAPHORA_PATTERN = re.compile(
    r"\b(it|its|that|this|those|these|they|them|their|he|she|above|same|else|more|also|another|what about|how about|and the|for that|of that)\b",
    re.IGNORECASE,
)
LEADING_ELLIPSIS = re.compile(r"^\s*(and|also|what about|how about|plus|then)\b", re.IGNORECASE)


def rewrite_query(question: str, history: List[ChatMessage]) -> str:
    """Resolve short or elliptical follow-up questions by anchoring with key terms from recent turns.

    Examples:
      Prev user: "What is the remote work reimbursement policy?"
      Follow-up: "What is the limit for that?"
      Rewritten: "What is the limit for that? remote work reimbursement policy"

      Prev user: "What is the Earned Leave entitlement?"
      Follow-up: "And the carry forward?"
      Rewritten: "And the carry forward? earned leave entitlement"
    """
    q = question.strip()
    if not history:
        return q

    user_turns = [m.content.strip() for m in history if m.role == "user" and m.content.strip()]
    if not user_turns:
        return q

    words = q.split()
    is_short = len(words) <= 10
    has_anaphora = bool(ANAPHORA_PATTERN.search(q))
    is_ellipsis = bool(LEADING_ELLIPSIS.search(q)) and len(words) <= 8
    if not ((is_short and has_anaphora) or is_ellipsis):
        return q

    # Collect distinct anchor terms from the most recent relevant user turn(s)
    prev_q = user_turns[-1]
    prev_tokens = tokenize(prev_q)
    cur_tokens = set(tokenize(q))
    missing = [t for t in dict.fromkeys(prev_tokens) if t not in cur_tokens][:8]
    if not missing:
        return q
    return f"{q} {' '.join(missing)}"
