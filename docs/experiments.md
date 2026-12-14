# What changed between 258K and 1M

[Home](../README.md) · [简体中文](experiments.zh-CN.md) · [Per-request CSV](../data/runs.csv)

## 1 · Fix the input and define the clocks

One local streaming client used temperature 0, sampling seed 42 and reasoning off. Each cold run started with the model loaded and `cache_n = 0`. Windows file caches were left alone. Trial order, memory pressure, thermal state, draft acceptance and generated text could affect results. Each full profile was measured once.

- **First token (TTFT)** runs from HTTP submission to the first streamed token. The initial prompt is processed during that wait. Model startup is excluded.
- **Decode** divides total generated tokens by total engine decode seconds. This excludes prefill. **Client rate** divides the same count by the summed request durations, including TTFT and stream completion.
- **Memory** was sampled about every two seconds. VRAM and RAM are system-wide samples. Commit is committed virtual memory relative to its limit. A sampled high point can miss a brief spike.
- **Accuracy** was scored separately. The field report and writing prompts exercise sustained output. Their prose quality was not graded. Several responses hit the token cap.

The [fixture generator](../bench/fixture.py) freezes the original checkpoint line positions. The small input has 5,179 ordinary rows, 258,046 visible tokens and 23 formatting tokens. The larger input has 20,976 rows, 1,044,420 visible tokens and the same overhead. The three named checkpoints occur near 6%, 50% and 94% of the prompt. The last instruction asks for their codes and a shift report.

## 2 · Test the storage path at 258,069 fresh tokens

| Run | Weights | Engine + KV | GPU / reserve | TTFT s | Output | Decode tok/s | Commit |
|---|---|---|---:|---:|---:|---:|---:|
| A0 | USB | USB | 16K / 2K | 224.73 | 512 | 24.1 | 91.44% |
| A1 | USB | USB | 16K / 2K | 225.75 | 512 | 26.3 | 85.60% |
| A2 | USB | USB | 16K / 2K | 211.81 | 448 | 29.1 | 85.43% |
| A3 | NVMe | USB | 16K / 2K | 212.86 | 418 | 44.4 | 86.97% |
| A4 | NVMe | USB | 32K / 4K | 212.03 | 412 | 40.1 | 89.71% |
| A5 | NVMe | USB | 16K / 2K | 217.08 | 512 | 44.9 | 87.31% |
| A6 | NVMe | NVMe | 16K / 2K | 190.48 | 458 | 52.3 | 81.32% |

**PLE read-ahead.** A0 is the older baseline. A1 repeated the unmodified profile during tuning. A2 enabled `STRATA_QWEN4_PLE_AHEAD=1` with direct PLE reads and three MTP drafts. The worker's cumulative PLE wait fell from 7.031 s to 3.744 s. Those counters span the whole process. We kept read-ahead enabled from A2 onward.

**Move the weights first.** A3 and A5 moved just the two weights to the internal NVMe. Cold decode rose from 29.1 to 44.4 and 44.9 tok/s. TTFT stayed near 3½ minutes. The larger A4 device working set also kept 8K at both edges. It decoded more slowly and used more commit. On a three-value follow-up, A3 got 1/3, A4 got 2/3 and both missed the maximum.

**Move the remaining runtime and KV.** A6 used internal NVMe throughout and recorded 52.3 tok/s. The first 256 report tokens alone were estimated at 49.15 tok/s from re-tokenized text and stream times. The different denominators explain the two values. This single run does not isolate the contribution of the executable, archive, filesystem cache or system load.

Short trials helped screen options before expensive long tests. S1–S5 used 91-token prompts on USB. Two drafts yielded 29.7 tok/s against 28.2 and 30.5 for three drafts without read-ahead. T1–T8 tested storage, threads and swaps. The 32-swap short trial reached 57.2 tok/s. The elastic expert flag was inactive in T2 and T3. On 32,587-token inputs, increasing prefill from 1,024 to 1,536 and 2,048 raised throughput from 1,226.8 to 1,268.8 and 1,306.9 tok/s. The full-length runs kept 1,024 because the larger batches were only tested on that shorter sample.

## 3 · Read a million tokens three times

Each profile used a 1,048,576-position window, Q8_0 KV, a 16,384-token GPU budget, 2,048 reserved generation positions, a 16 GiB disk allowance and 2,500 MiB for host experts. The [launch options](setup.md#profiles) separate these budgets.

| Run | Host KV MiB | Swaps | Score | Prefill tok/s | TTFT s | Decode tok/s | VRAM MiB | Commit |
|---|---:|---:|---|---:|---:|---:|---:|---:|
| M1 | 2,048 | 15 (auto) | mean | 1,099.9 | 951.66 | 36.4 | 6,539 | 93.11% |
| M2 | 1,024 | 32 | mean | 1,268.3 | 825.55 | 39.3 | 6,539 | 90.18% |
| M3 | 1,024 | 32 | max | 1,175.4 | 890.72 | 41.4 | 6,549 | 90.82% |

M2 changed host KV and swap count together. TTFT fell by 126.11 seconds relative to M1. M3 used maximum aggregation. Its cold decode rose while first-token delay increased by 65.17 seconds versus M2. All three returned 3/3 checkpoint codes. Neither scoring rule solved ordinary record retrieval.

| Cached writing | Output | Decode s | Client s | Decode tok/s | Client tok/s |
|---|---:|---:|---:|---:|---:|
| M1 · 2 turns | 1,039 | 20.8026 | 31.109 | 49.95 | 33.40 |
| M2 · 4 turns | 2,235 | 39.4117 | 61.015 | 56.71 | 36.63 |
| M3 · 2 turns | 1,024 | 19.8426 | 29.844 | 51.61 | 34.31 |

All of these turns reused over 1,044,000 tokens. M1 and M2 share their first two writing questions. M3 used a different Chinese question, with several intervening retrieval turns. Both M3 pieces hit 512 tokens. Including the first report in M3 yields 1,420 tokens in 29.4077 decode seconds, or 48.29 tok/s. The first 890.72 seconds of user wait remain outside that rate.

**Where the KV went.** The disk archive temporarily holds attention state outside the GPU and RAM budgets. At the end of M3 it held 13,622,546,432 bytes (12.69 GiB) and the engine reported zero storage errors. A clean unload released the test cache. Storing the original text separately is still useful for exact search.

The [upstream PolyStrata Qwen4 tests](https://github.com/simplexai-labs/PolyStrata/blob/main/docs/models/qwen4.md) describe a block-cache configuration. Here a patched KVMem worker managed tiered history. Differences in prompt length, cache strategy, operating system and workload make a direct speed ranking unreliable.

## 4 · Audit the ordinary records

M3 first asked for three quantities and the largest one, then three more using literal line prefixes. The next two turns repeated those questions with matching excerpts. Here are all six quantities from [the field-level data](../data/lookup.csv).

| ID | Source | Native | With excerpts |
|---|---:|---:|---:|
| `0000132` | 9,062 | 6,974 | 9,062 |
| `0010726` | 3,405 | 5,609 | 3,405 |
| `0020967` | 5,662 | 7,079 | 5,662 |
| `0001685` | 7,641 | 7,623 | 7,641 |
| `0010041` | 6,217 | 5,894 | 6,217 |
| `0018682` | 3,348 | 2,525 | 3,348 |

The native answer also missed the maximum for the first three. After augmentation it selected `0000132` correctly. Six new IDs across six sections gave 12/12 quantities and route IDs. Another three yielded 6/6 check types and locations. Missing ID `8076895` was correctly reported absent. The assisted total was 24 correct fields across 15 distinct IDs, plus the missing-ID check.

**Limits.** The initial task explicitly said to ignore routine records. The second audit withdrew that instruction. Assisted questions ran later in the same conversation. The six repeated answers are therefore a sequential demonstration. The nine additional IDs guard against simple repetition. A separate 2,000-row Chinese table with 40,046 tokens and no ignore instruction gave 7/9 for both native scoring rules and 9/9 with excerpts. That small control is reported as a summary only. None of these results estimates universal recall across formats.

[Explore the matcher and the separate Harness experiment](harness.md) · [Inspect every follow-up question](../bench/turns.json)
