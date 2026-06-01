"""RAG over kb/ — keyword retrieval with citation."""
import re
from pathlib import Path

from app.config import KB_DIR


def _load_kb() -> list[dict]:
    docs = []
    for path in sorted(KB_DIR.glob("*.md")):
        content = path.read_text(encoding="utf-8").strip()
        docs.append({
            "source": path.name,
            "title": content.split("\n")[0].lstrip("# ").strip(),
            "content": content,
            "keywords": _extract_keywords(content),
        })
    return docs


def _extract_keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    return set(words)


KB_DOCS = _load_kb()

PRODUCT_HELP_SIGNALS = [
    "how do i", "how to", "channel manager", "rate management", "ota review",
    "onboard", "change my rate", "respond to", "product", "feature", "console",
    "sync", "parity", "kyc", "dpdp",
]


def is_product_help(question: str) -> bool:
    q = question.lower()
    return any(s in q for s in PRODUCT_HELP_SIGNALS)


def rag_answer(question: str) -> dict:
    q_words = _extract_keywords(question)
    if not q_words:
        return {"answer": None, "source": None, "refused": True}

    best_score = 0
    best_doc = None
    for doc in KB_DOCS:
        overlap = len(q_words & doc["keywords"])
        # Boost for title/topic match
        title_words = _extract_keywords(doc["title"])
        overlap += len(q_words & title_words) * 2
        if overlap > best_score:
            best_score = overlap
            best_doc = doc

    if not best_doc or best_score < 2:
        return {
            "answer": None,
            "source": None,
            "refused": True,
            "note": "I don't have information about that in the product knowledge base.",
        }

    return {
        "answer": best_doc["content"],
        "source": best_doc["source"],
        "refused": False,
    }
