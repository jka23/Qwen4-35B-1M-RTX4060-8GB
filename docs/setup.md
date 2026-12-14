# Reproducing the Windows setup

[Home](../README.md) · [简体中文](setup.zh-CN.md) · [Measurement notes](experiments.md)

## Hardware and software

| Component | Recorded detail |
|---|---|
| Platform | Lenovo 83JJ, Windows 11 Home Chinese x64, 10.0.26300 |
| CPU | Intel Core i7-13650HX, 14 cores, 20 logical processors |
| Physical RAM | 2 × 12 GiB Ramaxel DDR5 SO-DIMMs, configured at 4800 MT/s |
| Graphics | NVIDIA GeForce RTX 4060 Laptop GPU, 8,188 MiB reported, driver 617.14 |
| Reported power limits | NVIDIA utility reported 55 W default and 140 W maximum. Actual power, clocks and temperature were not logged. |
| Internal | UMIS RPJYJ512MLR1QWY NVMe, 512 GB decimal. Final weights, runtime and temporary KV files. |
| External | LEGION PSSD, USB, 1.024 TB decimal. Initial placement and migration control. |
| Runtime | Windows x64 NVIDIA CUDA 12 bundle, KVMem v0.20.poly2, patched PolyStrata v0.2.20-poly.13 |

The [Qwen4 configuration](https://huggingface.co/Qwen/Qwen4-35B-A3B/blob/main/config.json) specifies 1,048,576 positions. Prompt formatting, previous replies, the next question and generation all consume this window. The device KV budget measures tokens. The separate host and disk limits measure bytes. The model uses selected history from tiered storage, so a successful full read alone says little about arbitrary record retrieval.

## Obtain the exact pair

Use the Windows NVIDIA package for **RTX 20/30/40** on the [KVMem release page](https://github.com/kvmem/kvmem/releases/tag/v0.20.poly2). Verify the archive against the release checksum before extraction. The recorded worker SHA-256 is `bbff0468076eaf7bb7a8ae96b1e8b1f06b160e68e026ba325ed99db74609be9a`. The package identifies [PolyStrata base commit 7c055a7](https://github.com/simplexai-labs/PolyStrata/blob/7c055a76967ea96006c82a996472f66daf0cad96/docs/models/qwen4.md) with KVMem patches.

Download the following two files separately into one weights directory and preserve their names. Pass the second file explicitly as the PLE component. Matching by the suffix `00002` alone can select a different build. Review the source model cards and terms before use.

1. [SC117 GSQ-RCO · IQ3_XXS · 15,537,914,144 bytes](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-GSQ-RCO-GGUF/blob/a2172b7ef252d1e0a0b533fe8dfb5d57c03cbc6f/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf)<br>
   `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf`<br>
   SHA-256 `8c10000e08a4c97def0fdddf0aeda3bb9c801c832eb256d56aee03c0b5e4b4f3`
2. [SC117 UD-Q4_K_XL · PLE IQ4_NL · 11,520,258,240 bytes](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF/blob/4506910f25535c114bb2139213518677e6c1335e/UD-Q4_K_XL/Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-00002-of-00002.gguf)<br>
   `Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-00002-of-00002.gguf`<br>
   SHA-256 `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4`

Together they occupy 25.20 GiB. The main file is about 14.47 GiB, the PLE file about 10.73 GiB. This specific combination was tested with this worker. The model is a third-party modification and its behavior may differ from the original Qwen release.

## Profiles

| Profile | Context | GPU budget / reserve | Host KV MiB | Disk KV MiB | Expert swaps | Score |
|---|---:|---:|---:|---:|---:|---|
| A6 | 262,144 | 16,384 / 2,048 | 2,048 | 4,096 | auto | mean |
| M1 | 1,048,576 | 16,384 / 2,048 | 2,048 | 16,384 | auto | mean |
| M2 | 1,048,576 | 16,384 / 2,048 | 1,024 | 16,384 | 32 | mean |
| M3 | 1,048,576 | 16,384 / 2,048 | 1,024 | 16,384 | 32 | max |

Common options in [the launcher](../scripts/poly2.ps1) follow. The final line is passed to the worker after the argument separator.

```text
--backend cuda --kv-type q8_0 --prefill 1024 --max-tokens 1024
--thinking-mode off --concurrency 1 --retained-sessions 1
--cache-min-tokens 2048 --mtp-drafts 3 --vram-reserve-mib 512
-- --ple-gguf <PLE> --ple-direct --ram-experts-mib 2500
```

The launcher enables `STRATA_QWEN4_PLE_AHEAD=1`, `STRATA_POLY_MIRROR=0` and `STRATA_KEEP_LEFTOVERS=1` for this process. The frontend raised the requested 512 MiB VRAM reserve to 640 MiB on this setup. The worker reported another 80 MiB for graphs and drafting, for 720 MiB effective. Auto swaps varied with startup measurements.

## Run a test

Use a dedicated idle test machine or a separate testing session. Keep the checkout, bundle and weights on the same internal NVMe to reproduce A6 or the M profiles. The commands assume the bundle and weights directories are siblings of the checkout. The bundle root contains `runtime`, `tools`, `workers` and `backends`. Run from the checkout in Windows PowerShell 5.1 or PowerShell 7 with NVIDIA tools on PATH, Python 3.10+ and Node.js 20+ for M3.

1. Start with [offline checks](../README.md#verify-the-results-without-a-gpu). Plan only prints settings. Check only verifies files, with optional full weight hashing. Hashing reads about 25 GiB and can warm the filesystem cache.
2. Set aside at least 6,700 MiB free VRAM and 21 GiB free disk space for M profiles **after** installing the assets. A6 reserves 9 GiB free disk space. Check system commit headroom in Task Manager. M1 peaked above 93% here. Close unrelated workloads first. The public client does not automatically abort under memory pressure.
3. Use the first console for the launcher. It exports the tokenizer locally, runs the bundle's configuration check and starts a loopback-only server in the foreground. It refuses another Strata worker or a busy test port.

```powershell
$bundle = (Resolve-Path ..\kvmem-v0.20.poly2).Path
$models = (Resolve-Path ..\weights).Path
.\scripts\poly2.ps1 -Action Plan -Profile M3
.\scripts\poly2.ps1 -Action Check -Bundle $bundle -Models $models -VerifyHashes
.\scripts\poly2.ps1 -Action Start -Profile M3 -Bundle $bundle -Models $models
```

4. After the model is loaded, use a second console. Status should show `Loaded` true and `Active` zero. Keep other clients off this instance. A new run needs a fresh prefix. A live replay sends large requests, occupies the server and changes its cache.

```powershell
.\scripts\poly2.ps1 -Action Status
python bench/replay.py M3 --run
.\scripts\poly2.ps1 -Action Stop
```

Replace M3 in **both** commands with A6, M1 or M2 as appropriate. For a single initial request use `python bench/replay.py M3 --run --cold-only`. Restart the test instance before repeating. The replay client verifies context size and cache state. It cannot distinguish all launch flags across the three M profiles. Check the chosen plan.

The reproduction wrapper uses `127.0.0.1:18212` and stores temporary files under ignored `artifacts/`. For assisted turns, a Node subprocess prepares the original excerpts before sending the HTTP request. The measured setup did this inside a local proxy. Engine counters are directly comparable in definition. Client times for the new wrapper exclude that local preparation.

## Troubleshooting

- **Stop refused** — wait for the active request to finish. Stop verifies the launch record, listener, executable, unique log argument, model and idle state, unloads the worker, then ends the matching test frontend. If metadata was lost, use the original test console once idle. Avoid terminating processes by image name.
- **Memory or disk pressure** — end the test safely, review free disk space and system commit, then try A6. KV files hold temporary attention state and may contain sensitive data. Only clean up a completed test directory after unloading its worker. Keep local model settings and KV files private.
- **Unexpected token count** — check both hashes, tokenizer export, chat template, reasoning mode and other clients. A 1M cold input here is 1,044,420 visible tokens plus 23 formatting tokens. Shorter output or a token limit can change later totals.
- **Missing IDs** — inspect a sample row, preserve leading zeros, check delimiters and duplicate IDs, and search the original source. [Harness examples](harness.md) cover a failed line-start pattern.

The scripts are portable reproductions of the tested settings. The public wrapper was checked offline against saved inputs, timing data and matching rows. It has not undergone a fresh end-to-end GPU run.
