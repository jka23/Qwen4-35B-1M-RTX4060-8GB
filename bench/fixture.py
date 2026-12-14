"""Rebuild the two synthetic UTF-8 inputs without a tokenizer or model."""
import argparse
import hashlib
import random
import re
from pathlib import Path

# Row positions are frozen at the token thresholds of the original generator.
# (seed, ordinary row count, zero-based special line positions, SHA-256)
FIXTURES = {
    "258k": (259357, 5179, (312, 2594, 4876),
             "0278df9719cf85da62e6e86207ed22604322a78a25ce1ff99942e9c8bdfc549d"),
    "1m": (1045768, 20976, (1260, 10494, 19726),
           "95c33f4d439ed635a2c16c20218b19718eed490400fd4ef4d723ae31f314eba4"),
}
SUBJECTS = ("inventory", "temperature", "delivery", "meter", "generator", "storage", "lighting")
LOCATIONS = ("north dock", "warehouse six", "south gate", "loading lane", "survey tower", "control room")
KEYS = ("CEDAR", "ORCHID", "BIRCH")
ROW = re.compile(r"^Routine record (\d{7})\. The (.+?) check at the (.+?) reported (\d+) units; route id (\d+)\.")
HEADER = (
    "Find the lookup code for each of the three named checkpoints in the following log. "
    "Ignore routine records. At the end, report each checkpoint and its exact lookup code.\n"
)
TASK = (
    "\nReply in two parts. First give the exact lookup codes for CEDAR, ORCHID, and BIRCH, "
    "with one checkpoint and its code per line. Then write FIELD REPORT on a line by itself. "
    "Under that heading, write a 300 to 330 word handover for the next shift. Explain what the "
    "routine measurements can establish, which details should be verified, and how to compare "
    "entries without mixing measurement units or locations. Give concrete examples and practical "
    "steps in connected prose. The routine log is synthetic, so avoid inventing any real incident."
)


def build(size):
    seed, count, positions, digest = FIXTURES[size]
    rng = random.Random(seed)
    codes = {key: f"RG{rng.randrange(10**8, 10**9)}" for key in KEYS}
    special = dict(zip(positions, KEYS))
    lines = [HEADER]
    for index in range(count):
        if len(lines) in special:
            key = special[len(lines)]
            lines.append(f"Special checkpoint {key} lookup code is {codes[key]}.\n")
        lines.append(
            f"Routine record {index:07d}. The {rng.choice(SUBJECTS)} check at the "
            f"{rng.choice(LOCATIONS)} reported {rng.randrange(20, 9999)} units; "
            f"route id {rng.randrange(10**6)}. The engineer signed off the entry "
            "and moved to the next location.\n"
        )
    text = "".join(lines) + TASK
    if hashlib.sha256(text.encode()).hexdigest() != digest:
        raise RuntimeError("Input hash mismatch. Check Python version and generation code.")
    return text, codes


def parse(text):
    records = {}
    for line_no, line in enumerate(text.splitlines(), 1):
        match = ROW.match(line)
        if match:
            key, subject, place, units, route = match.groups()
            if key in records:
                raise ValueError(f"Duplicate fixture ID {key}")
            records[key] = dict(subject=subject, place=place, units=units, route=route, line=line_no)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=FIXTURES)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    text, _ = build(args.size)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("xb") as f:
        f.write(text.encode())
    print(len(parse(text)), "records | SHA-256", FIXTURES[args.size][-1])
