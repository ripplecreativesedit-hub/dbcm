"""Canonical reference-mode copy shared by narration, cards, and visual search."""
from __future__ import annotations
import re

_STOP = {"about", "after", "again", "against", "and", "are", "being", "could", "from", "here", "into", "just", "that", "the", "their", "them", "there", "these", "this", "those", "under", "what", "when", "where", "which", "while", "with", "would", "your", "you", "they", "then", "than", "have", "has", "will", "were", "was", "into", "over", "very", "more", "most", "such", "some", "only", "much", "like", "does", "mean", "means", "from", "onto", "part", "story", "report"}


def _first_sentence(text: str) -> str:
    text = str(text or "").strip()
    if not text:
        return ""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return parts[0] if parts else text


def _comment_keyword(cta: str) -> str:
    match = re.search(r"\bcomment\s+['\"“‘]?([A-Za-z0-9_]+)", str(cta or ""), re.IGNORECASE)
    return match.group(1).upper() if match else "FOLLOW"


def build_reference_copy(script: dict) -> dict:
    hook = str(script.get("hook") or script.get("yt_title") or "Here is the latest AI update").strip()
    detail = _first_sentence(script.get("body") or "") or hook
    payoff = str(script.get("payoff") or script.get("loop_line") or "").strip()
    keyword = _comment_keyword(script.get("cta"))
    cta_line = f"Comment {keyword}."
    narration_segments = [
        hook,
        detail,
        f"{payoff} {cta_line}".strip(),
    ]
    narration = " ".join(narration_segments)

    stop = _STOP
    sections = [hook, detail, payoff]
    search_terms = script.get("search_terms", [])
    if not isinstance(search_terms, list):
        search_terms = [str(search_terms)]
    queries = []
    for i, section in enumerate(sections):
        words = re.findall(r"[A-Za-z0-9]+", section)
        topical = [w for w in words if len(w) > 2 and w.lower() not in stop]
        query = " ".join(topical[:5])
        if i < len(search_terms):
            extra = re.sub(r"[^A-Za-z0-9 ]", " ", str(search_terms[i])).strip()
            if extra:
                query = f"{extra} {query}".strip()
        queries.append(query[:90])

    combined = " ".join([hook, detail, payoff]).lower()
    if any(term in combined for term in ("password", "leak", "credential", "github", "hacker", "security", "secret")):
        queries = [
            "cybersecurity password laptop person typing",
            "GitHub password breach computer screen",
            "digital lock network cyber attack security",
        ]
    elif any(term in combined for term in ("chip", "data center", "datacenter", "server", "compute")):
        queries = [
            "AI data center server racks",
            "semiconductor AI chip factory closeup",
            "electric power grid data center",
        ]

    return {
        "hook": hook,
        "detail": detail,
        "payoff": payoff,
        "cta_keyword": keyword,
        "cta_line": cta_line,
        "narration": narration,
        "narration_segments": narration_segments,
        "prompts": narration_segments,
        "replies": ["", "", ""],
        "card_titles": [hook, detail, payoff],
        "card_summaries": [detail, payoff, cta_line],
        "search_queries": queries,
    }
