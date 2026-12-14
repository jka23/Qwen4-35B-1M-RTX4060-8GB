# Qwen4-35B-A3B on an 8 GiB RTX 4060 Laptop

**English** · [简体中文](README_CN.md)　|　[Setup](docs/setup.md) · [Tuning log](docs/experiments.md) · [DeepSeek Harness](docs/harness.md) · [Data](data/README.md)

How much of a million-token window can one Windows laptop actually use? On this machine, the final profile read **1,044,443 fresh tokens**. The first token arrived after **14 min 51 s**. The first response decoded at **41.4 tok/s**. Two later writing turns reused the prefix and averaged **51.61 tok/s** during decoding, or **34.31 tok/s** including client wait time.

The harder test was finding an ordinary number. The model returned all three announced codes, then missed all six values requested by ID. Passing the matching source lines to the model recovered **6/6** values. A separate set of nine previously unqueried records scored **18/18** fields with this assistance.

![Cold decode, cached writing and first-token delay across six configurations](assets/throughput.svg)

## What ran

| Component | Test system |
|---|---|
| Laptop | Lenovo 83JJ · Intel Core i7-13650HX · 14 cores / 20 threads |
| Memory | 24 GiB DDR5-4800 · 2 × 12 GiB |
| GPU | GeForce RTX 4060 Laptop GPU · 8,188 MiB reported · driver 617.14 |
| Storage | 1 TB USB SSD during tuning · 512 GB internal NVMe for the final runs |
| Software | Windows 11 Home x64 build 26300 · [KVMem v0.20.poly2](https://github.com/kvmem/kvmem/releases/tag/v0.20.poly2) · PolyStrata v0.2.20-poly.13 with KVMem patches |
| Model | Custom SC117 abliterated GGUF pair · GSQ-RCO IQ3_XXS main + IQ4_NL PLE · 25.20 GiB total · separate Q8_0 KV |

The [setup guide](docs/setup.md) identifies both files by pinned revision, size and SHA-256. This is an independent field report using modified weights. The two files come from different quantization sets.

## Four runs worth comparing

| Profile | Fresh input | First token | Cold output | Cold decode | Cached writing | Client rate for that writing |
|---|---:|---:|---:|---:|---:|---:|
| A6 · 258K on NVMe | 258,069 | 190.48 s | 458 | 52.3 | — | — |
| M1 · 2 GiB host KV, auto swaps | 1,044,443 | 951.66 s | 399 | 36.4 | 49.95 | 33.40 |
| M2 · 1 GiB, 32 swaps, mean | 1,044,443 | 825.55 s | 399 | 39.3 | 56.71 | 36.63 |
| M3 · 1 GiB, 32 swaps, max | 1,044,443 | 890.72 s | 396 | 41.4 | 51.61 | 34.31 |

Rates are output tokens per second. Each profile had one full cold read with the model already loaded and zero reused prefix tokens. The writing columns pool 2, 4 and 2 responses respectively. Their prompts differ. The short retrieval replies are excluded. [All 49 requests](data/runs.csv) include token counts and timing denominators.

- **For shorter work**, A6 used a 262,144-position window and cut the first wait substantially.
- **For long conversations**, M2 was fastest on this sample of cached writing. M3 was the final configuration used for the retrieval tests. The last M3 turn occupied 1,048,162 of 1,048,576 positions, leaving only 414.
- **For exact values**, keep the source accessible. The [local text matcher](retrieval/lookup.mjs) reads user text. In [run H2](docs/harness.md#measured-results), DeepSeek Harness (DSH) used built-in file search to recover all 18 fields and correctly flag one missing ID.

**The engine averaged 79.07 tok/s during decoding on DSH file-search tasks.** Across [five CLI runs](data/harness.csv) (H1–H5, including the failed lookup in H4), the engine generated 21,644 tokens in 273.735 seconds. DSH searched the million-token file on demand. The largest single input was 28,253 tokens. The count includes reasoning and tool-call tokens. Timing excludes prefill and tool execution.

## Verify the results without a GPU

From the repository root, Python 3.10+ is enough for the first three commands. The last command also uses Node.js 20+.

```sh
python bench/verify.py
python bench/fixture.py 1m artifacts/work/records.log
python bench/replay.py M3
node --test tests/lookup.test.mjs
```

The generator refuses to overwrite an existing file. The replay command above is an offline preview. [Run on a dedicated Windows test server](docs/setup.md#run-a-test) for a live replay, including the separate 258K profile. A full run can use most of the machine's memory commit limit and more than 12 GiB of disk KV.

## What this evidence supports

These were single-client measurements on one laptop, recorded in December 2026. The synthetic task explicitly told the model to ignore routine records before asking about them later. Direct and assisted questions ran in sequence, so the histories differ. The [tuning log](docs/experiments.md) includes the slower settings, prompt bias, a separate Chinese table, and limits of the tests.

The repository contains original scripts, synthetic questions and selected measurements. Model weights, third-party runtimes, raw conversations, local settings and KV files stay outside the repository. If sharing a reproduction, report the profile, token counts, cache reuse, time to first token and decode time. Review any logs for private data first.

## AI collaboration

The project author set the goal of testing a million-token context on a laptop with 8 GiB of VRAM, provided the hardware and local deployment, and decided what to share publicly.

**OpenAI Codex** assisted with tuning inference settings, writing the benchmark scripts and exact lookup module, checking the measurements against run logs, and preparing the English and Chinese documentation. The performance figures come from actual runs on the test laptop.
