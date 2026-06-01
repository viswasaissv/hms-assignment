"""2-stage intent classifier: rules → enhanced heuristics (optional LLM fallback)."""
import json
import re
import time
from dataclasses import dataclass

from app.config import CONFIDENCE_THRESHOLD, INTENTS, OPENAI_API_KEY

# Stage 1: high-confidence keyword rules
RULES: list[tuple[str, list[str], float]] = [
    ("wakeup", [
        r"wake\s*(up|me)?", r"wake\s*up\s*call", r"alarm", r"5:?\d{2}\s*(am|subah)",
        r"subah\s*(\d|utha)", r"morning\s*call",
    ], 0.92),
    ("cancellation", [
        r"\bcancel(l)?(ation|led| kar| karo| karna| kardo| kar do)\b",
        r"\bcancel\b.*\bbooking\b", r"booking.*\bcancel\b",
    ], 0.88),
    ("complaint", [
        r"\b(not working|broken|bad|cold|dirty|smell|problem|issue|complain)\b",
        r"\b(kharab|kaam nahi|ganda|bekar)\b", r"AC.*not", r"food.*bad",
    ], 0.90),
    ("booking", [
        r"\b(book|reserve|reservation|room available|room for|need a room)\b",
        r"\b(check.?in|check in|stay for|night for)\b",
        r"\b(kal ka room|room milega|book karo|book kar)\b",
        r"\bavailable\b.*\broom\b", r"\broom\b.*\bavailable\b",
    ], 0.87),
    ("faq", [
        r"\b(checkout|check.?out|wifi|password|parking|rent|deposit|food|mess)\b",
        r"\b(kya hai|kitna|time|policy)\b", r"^hi$", r"^hello$", r"^namaste$",
        r"what (is|time|are)", r"how (much|do|can)",
    ], 0.85),
]

# Ambiguous cancellation phrases — lower confidence, trigger confirm guard
AMBIGUOUS_CANCEL = [
    r"maybe cancel", r"not sure", r"cancel or change", r"thinking about cancel",
    r"soch raha", r"shayad cancel", r"might cancel",
]

MIXED_INTENT_PATTERNS = [
    (r"book.*wifi|wifi.*book", "booking"),
    (r"book.*checkout|checkout.*book", "booking"),
]


@dataclass
class ClassifyResult:
    intent: str
    confidence: float
    latency_ms: float
    stage: str


def _match_rules(text: str) -> tuple[str, float] | None:
    lower = text.lower().strip()
    best_intent = None
    best_conf = 0.0

    for intent, patterns, base_conf in RULES:
        for pat in patterns:
            if re.search(pat, lower, re.I):
                if base_conf > best_conf:
                    best_conf = base_conf
                    best_intent = intent

    if best_intent:
        # Penalize ambiguous cancellation
        for amb in AMBIGUOUS_CANCEL:
            if re.search(amb, lower, re.I):
                return ("cancellation", min(best_conf, 0.45))

        # Mixed intent — pick primary (booking wins over faq)
        for pat, primary in MIXED_INTENT_PATTERNS:
            if re.search(pat, lower, re.I):
                return (primary, best_conf * 0.85)

        return (best_intent, best_conf)
    return None


def _heuristic_fallback(text: str) -> tuple[str, float]:
    """Stage 2: scoring-based fallback when rules don't match."""
    lower = text.lower()
    scores = {i: 0.0 for i in INTENTS}

    word_sets = {
        "booking": ["room", "book", "reserve", "available", "night", "checkin", "stay", "kal", "milege"],
        "cancellation": ["cancel", "cancelled", "refund", "karo", "karna"],
        "faq": ["what", "when", "how", "time", "wifi", "password", "rent", "deposit", "checkout", "kya", "kitna"],
        "complaint": ["broken", "not working", "bad", "cold", "dirty", "problem", "complaint", "kharab"],
        "wakeup": ["wake", "alarm", "morning call", "am", "subah", "uthao"],
    }

    for intent, words in word_sets.items():
        for w in words:
            if w in lower:
                scores[intent] += 0.15

    for amb in AMBIGUOUS_CANCEL:
        if re.search(amb, lower, re.I):
            scores["cancellation"] = 0.35

    best = max(scores, key=scores.get)
    conf = min(scores[best], 0.55)
    if conf < 0.2:
        return ("faq", 0.35)
    return (best, conf)


def _llm_classify(text: str, cfg: dict) -> tuple[str, float] | None:
    if not OPENAI_API_KEY:
        return None
    try:
        import urllib.request
        payload = json.dumps({
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": (
                    f"Classify hotel guest message into exactly one intent: {INTENTS}. "
                    f"Return JSON {{\"intent\": \"...\", \"confidence\": 0.0-1.0}}. "
                    f"Property language hint: {cfg.get('language', 'en')}. "
                    "If ambiguous cancellation (maybe, not sure), confidence must be below 0.5."
                )},
                {"role": "user", "content": text},
            ],
            "temperature": 0,
        }).encode()
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=payload,
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content.strip().strip("`").replace("json", ""))
        intent = parsed.get("intent", "faq")
        if intent not in INTENTS:
            intent = "faq"
        return (intent, float(parsed.get("confidence", 0.5)))
    except Exception:
        return None


def classify(text: str, cfg: dict | None = None) -> ClassifyResult:
    cfg = cfg or {}
    t0 = time.perf_counter()

    rule_hit = _match_rules(text)
    if rule_hit and rule_hit[1] >= 0.7:
        intent, conf = rule_hit
        return ClassifyResult(intent, conf, (time.perf_counter() - t0) * 1000, "rules")

    llm = _llm_classify(text, cfg)
    if llm and llm[1] >= 0.5:
        intent, conf = llm
        return ClassifyResult(intent, conf, (time.perf_counter() - t0) * 1000, "llm")

    if rule_hit:
        intent, conf = rule_hit
        return ClassifyResult(intent, conf, (time.perf_counter() - t0) * 1000, "rules_low")

    intent, conf = _heuristic_fallback(text)
    return ClassifyResult(intent, conf, (time.perf_counter() - t0) * 1000, "heuristic")


def needs_human(confidence: float) -> bool:
    return confidence < CONFIDENCE_THRESHOLD


def needs_cancel_confirm(intent: str, confidence: float, text: str) -> bool:
    """False-positive guard: never auto-cancel on low confidence or ambiguity."""
    if intent != "cancellation":
        return False
    lower = text.lower()
    for amb in AMBIGUOUS_CANCEL:
        if re.search(amb, lower, re.I):
            return True
    from app.config import CANCELLATION_MIN_CONFIDENCE
    return confidence < CANCELLATION_MIN_CONFIDENCE
