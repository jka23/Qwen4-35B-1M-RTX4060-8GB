"""Offline audit of the published measurements. Requires only Python 3.10+."""
import csv
import json
from pathlib import Path

from fixture import FIXTURES, build, parse

ROOT = Path(__file__).resolve().parents[1]
WRITING = {"continue", "english", "chinese", "cn2", "en2"}


def check(condition, label):
    if not condition:
        raise ValueError(label)


def read(name):
    with (ROOT / "data" / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rates(rows):
    tokens = sum(int(r["output_tokens"]) for r in rows)
    seconds = sum(float(r["decode_ms"]) for r in rows) / 1000
    elapsed = sum(float(r["elapsed_s"]) for r in rows)
    return tokens, tokens / seconds, tokens / elapsed


def main():
    records = {}
    for size, (_, count, _, digest) in FIXTURES.items():
        text, _ = build(size)
        records = parse(text)
        check(len(records) == count, size)
        print(size, count, digest)
    cases = read("lookup.csv")
    names = {"count": "units", "location": "place"}
    scores = {}
    seen = set()
    for r in cases:
        phase, key, field = r["phase"], r["id"], r["field"]
        check((phase, key, field) not in seen, "duplicate field")
        seen.add((phase, key, field))
        check(r["expected"] == records[key][names.get(field, field)], r)
        ok = int(r["expected"] == r["observed"])
        check(ok == int(r["correct"]), r)
        scores.setdefault(phase, []).append(ok)
    summary = {p: (sum(s), len(s)) for p, s in scores.items()}
    check(summary == {"raw-a": (0, 3), "raw-b": (0, 3), "lookup-a": (3, 3),
                      "lookup-b": (3, 3), "blind": (12, 12), "labels": (6, 6)}, summary)
    check("8076895" not in text, "missing-key collision")
    print("Fields (correct, total)", summary)

    rows = read("runs.csv")
    check(len({(r["run"], r["phase"]) for r in rows}) == len(rows) == 49, "run count")
    for r in rows:
        total = int(r["input_tokens"])
        check(total == int(r["cache_tokens"]) + int(r["new_tokens"]), r)
        check(abs(rates([r])[1] - float(r["decode_tps"])) < .11, r)
        check(0 < float(r["ttft_s"]) <= float(r["elapsed_s"]), r)
        if r["phase"] in {"cold", "lookup-258k"}:
            check(total == (1044443 if r["phase"] == "cold" else 258069), r)
            check(r["cache_tokens"] == "0" and r["marker_hits"] == "3", r)
    plan = json.loads((ROOT / "bench" / "turns.json").read_text(encoding="utf-8"))
    plan["M1"] = plan["M2"][:4]
    for run, expected in {"M1": (1039, 49.95), "M2": (2235, 56.71), "M3": (1024, 51.61)}.items():
        group = [r for r in rows if r["run"] == run]
        check([r["phase"] for r in group] == [turn[0] for turn in plan[run]], run)
        check(all(int(r["cache_tokens"]) >= 1044000 for r in group[1:]), run)
        writing = [r for r in group if r["phase"] in WRITING]
        tokens, decode, client = rates(writing)
        check((tokens, round(decode, 2)) == expected, run)
        occupied = max(int(r["input_tokens"]) + int(r["output_tokens"]) for r in group)
        check(occupied <= 1048576, run)
        print(f"{run} | writing {tokens} tokens | decode {decode:.2f} | client {client:.2f}"
              f" | peak context {occupied:,}")
    steps = read("harness.csv")
    check(len(steps) == 24, "step count")
    for run, expected in zip(("H1", "H2", "H3", "H4", "H5", "H6"),
                             (81.50, 81.24, 77.26, 80.81, 71.40, 89.13)):
        group = [r for r in steps if r["run"] == run]
        tokens = sum(int(r["output_tokens"]) for r in group)
        rate = tokens * 1000 / sum(float(r["decode_ms"]) for r in group)
        peak = max(int(r["input_tokens"]) for r in group)
        check(round(rate, 2) == expected, run)
        print(f"{run} | {len(group)} steps | decode {rate:.2f} | max input {peak:,}")
    print("PASS | 49 requests, 30 fields, 24 Harness steps")


if __name__ == "__main__":
    main()
