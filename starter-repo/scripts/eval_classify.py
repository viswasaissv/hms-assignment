"""Evaluate intent classification against labeled_messages.json."""
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.orchestration.classifier import classify

SEED = Path(__file__).resolve().parent.parent / "seed" / "labeled_messages.json"
PROPS = Path(__file__).resolve().parent.parent / "seed" / "properties.json"


def main():
    messages = json.loads(SEED.read_text(encoding="utf-8"))
    configs = {c["property_id"]: c for c in json.loads(PROPS.read_text(encoding="utf-8"))}

    correct = 0
    latencies = []
    for msg in messages:
        cfg = configs.get(msg["property_id"], {})
        result = classify(msg["text"], cfg)
        latencies.append(result.latency_ms)
        ok = result.intent == msg["intent"]
        if ok:
            correct += 1
        status = "OK" if ok else "MISS"
        print(f"{status} {msg['message_id']}: expected={msg['intent']} got={result.intent} conf={result.confidence:.2f}")

    latencies.sort()
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0
    print(f"\nAccuracy: {correct}/{len(messages)} ({100*correct/len(messages):.1f}%)")
    print(f"P95 latency: {p95:.2f}ms")


if __name__ == "__main__":
    main()
