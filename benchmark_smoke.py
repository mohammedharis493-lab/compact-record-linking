"""Synthetic smoke benchmark; provisional conservative expectations, not training data."""
import json
from decimal import Decimal
from pathlib import Path
from matching import Record, reconcile

def make(row):
    key, identifier, name, amount, document, date = row
    return Record(key, identifier, name, Decimal(amount), document, date)

def main():
    cases = json.loads(Path(__file__).with_name("synthetic_smoke.json").read_text(encoding="utf-8"))
    failures = 0
    for case in cases:
        result = reconcile([make(r) for r in case["books"]], [make(r) for r in case["source"]])
        actual = {(m.left_key, m.right_key) for m in result.matches}
        expected = set(map(tuple, case["confirmed"]))
        suggested = {(s.left_key, s.right_key) for s in result.suggestions}
        wanted = set(map(tuple, case["review"]))
        ok = actual == expected and wanted <= suggested and not any(a in {m.left_key for m in result.matches} or b in {m.right_key for m in result.matches} for a,b in suggested)
        failures += not ok
        print(case["case"], "PASS" if ok else "FAIL", "confirmed=", sorted(actual), "expected=", sorted(expected), "review_recalled=", wanted <= suggested)
    print(f"cases={len(cases)} failures={failures}")
    return int(failures > 0)

if __name__ == "__main__":
    raise SystemExit(main())