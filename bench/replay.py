"""Recreate the long-context requests. Preview is offline. --run uses a dedicated local server."""
import argparse
import http.client
import json
import re
import shutil
import subprocess
from pathlib import Path
from time import monotonic

from fixture import build, parse

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen4-35b-a3b-gsq-rco-iq3_xxs-poly2"
PORT = 18212
ASSISTED = {"english", "lookup-a", "lookup-b", "blind", "chinese", "absent", "labels"}


def plan(profile):
    turns = json.loads((ROOT / "bench" / "turns.json").read_text(encoding="utf-8"))
    turns["M1"] = turns["M2"][:4]
    turns["A6"] = [["lookup-258k", 512, ""]]
    return turns[profile]


def prepare(history, selected):
    result = subprocess.run(
        ["node", str(ROOT / "retrieval" / "prepare.mjs")],
        input=json.dumps(dict(messages=history, selected=selected), ensure_ascii=False).encode(),
        stdout=subprocess.PIPE, check=True, timeout=60,
    )
    return json.loads(result.stdout)


def status():
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=15)
    try:
        conn.request("GET", "/v1/status")
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Status endpoint returned {response.status}")
        return json.load(response)
    finally:
        conn.close()


def assert_ready(state, context, last):
    if (state["model"] != MODEL or not state["loaded"] or state["context"]["native"] != context
            or state["activity"]["in_flight"] != 0 or (state.get("last_timings") or None) != last):
        raise RuntimeError("Use a freshly loaded, idle, matching test server. History changed or port is busy.")


def complete(messages, limit):
    body = json.dumps(dict(model=MODEL, messages=messages, temperature=0, seed=42,
                           reasoning_effort="off", max_completion_tokens=limit, stream=True,
                           stream_options={"include_usage": True}), ensure_ascii=False).encode()
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=3600)
    answer, first, usage, done = [], None, None, False
    try:
        start = monotonic()
        conn.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Chat endpoint returned {response.status}. Check context and engine logs.")
        for line in response:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                done = True
                break
            if not data:
                continue
            event = json.loads(data)
            if event.get("error"):
                raise RuntimeError("Engine stream reported an error.")
            usage = event.get("usage") or usage
            for choice in event.get("choices", []):
                delta = choice.get("delta", {})
                piece = delta.get("content") or ""
                if first is None and (piece or delta.get("reasoning_content")):
                    first = monotonic() - start
                answer.append(piece)
        elapsed = monotonic() - start
    finally:
        conn.close()
    if not (done and usage and first is not None):
        raise RuntimeError("Incomplete stream or missing usage.")
    return "".join(answer), first, elapsed, usage


def score(phase, answer, question, codes, records):
    if phase in {"lookup-258k", "cold"}:
        hits = sum(bool(re.search(rf"\b{key}\b[^\n]*?\b{code}\b", answer, re.I))
                   for key, code in codes.items())
        return f"markers {hits}/3"
    if phase == "absent":
        return "missing " + str(answer.strip(' \r\n“”！!。.') == "未找到")
    ids = re.findall(r"(?<!\d)\d{7}(?!\d)", question)
    if not ids:
        return ""
    expected = ("subject", "place") if phase == "labels" else (
        ("units", "route") if phase == "blind" else ("units",)
    )
    hits = 0
    for key in ids:
        lines = [line for line in answer.replace("*", "").replace(",", "").splitlines()
                 if re.search(rf"(?<!\d){key}(?!\d)", line) and "MAX" not in line.upper()]
        if len(lines) != 1:
            continue
        value = lines[0].split(key, 1)[1]
        if phase == "labels":
            values = [part.strip().lower() for part in value.strip().strip("|").split("|")]
        else:
            values = re.findall(r"\d+", value)
        if len(values) == len(expected):
            hits += sum(val == records[key][field] for val, field in zip(values, expected))
    result = f"fields {hits}/{len(ids) * len(expected)}"
    if phase in {"compare", "raw-a", "lookup-a"}:
        winner = max(ids, key=lambda key: int(records[key]["units"]))
        result += " max " + str(bool(re.search(rf"MAX[^\d\n]{{1,20}}{winner}(?!\d)", answer, re.I)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["A6", "M1", "M2", "M3"])
    parser.add_argument("--run", action="store_true", help="consume the test server and replace its KV prefix")
    parser.add_argument("--cold-only", action="store_true")
    args = parser.parse_args()
    turns = plan(args.profile)
    if args.cold_only:
        turns = turns[:1]
    small = args.profile == "A6"
    context = 262144 if small else 1048576
    source, codes = build("258k" if small else "1m")
    records = parse(source)
    lines = source.splitlines()
    print(f"{len(records)} synthetic rows | {context} positions | " + " > ".join(t[0] for t in turns))
    if not args.run:
        print("Preview only. --run sends the sequence to the dedicated loopback test server.")
        return
    if args.profile == "M3" and len(turns) > 1 and not shutil.which("node"):
        parser.error("Install Node.js for the M3 lookup bridge before starting.")
    history, selected, last = [], [0], None
    for index, (phase, limit, question) in enumerate(turns):
        history.append({"role": "user", "content": question or source})
        messages = history
        if args.profile == "M3" and phase in ASSISTED:
            selected.append(len(history) - 1)
            prepared = prepare(history, selected)
            messages = prepared["messages"]
            info = prepared["info"]
            if phase not in {"english", "chinese"} and not info:
                raise RuntimeError(f"Lookup unexpectedly inactive on {phase}")
            if info and any(lines[r["line"] - 1] != r["text"] for r in info["rows"]):
                raise RuntimeError("Excerpt verification failed.")
        assert_ready(status(), context, last)
        print(f"Running {phase} ...", flush=True)
        answer, ttft, elapsed, usage = complete(messages, limit)
        current = status()
        last = current["last_timings"]
        assert_ready(current, context, last)
        cached, new = last["cache_n"], last["prompt_n"]
        if usage["prompt_tokens"] != cached + new or last["predicted_n"] != usage["completion_tokens"]:
            raise RuntimeError("Timing/usage mismatch. Check for another client.")
        if index == 0 and (cached or new != (258069 if small else 1044443)):
            raise RuntimeError("Cold input differs. Check the tokenizer, template and prefix cache.")
        if index and cached < 1044000:
            raise RuntimeError("Lost million-token prefix reuse.")
        n, ms = last["predicted_n"], last["predicted_ms"]
        report = score(phase, answer, question, codes, records)
        print(f"{phase} | new {new} cached {cached} | output {n} in {ms} ms"
              f" | {1000*n/ms:.2f} tok/s | TTFT {ttft:.3f}s elapsed {elapsed:.3f}s | {report}", flush=True)
        history.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
