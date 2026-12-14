# Data guide · 数据说明

[English overview](../README.md) · [中文首页](../README_CN.md) · [Experiment notes](../docs/experiments.md) · [调优记录](../docs/experiments.zh-CN.md)

These tables contain selected fields from the measurements, without local paths, original transcripts, timestamps or device identifiers. Counts refer to tokens unless stated otherwise. Each row represents a request, a field or an agent step as specified below.

数据表只保留实测所需字段，已去掉本机路径、原始对话、时间戳和设备唯一标识。除另有说明外，计数单位为 token。三张表分别按请求、字段及代理步骤记录。

## [runs.csv](runs.csv) · 49 requests / 49 条请求

| Run | Test | 测试内容 |
|---|---|---|
| A0–A6 | 258K baselines, PLE prefetch, storage and window controls | 258K 基线、PLE 预读、存储及工作集对照 |
| M1–M3 | Full cold reads and all subsequent turns | 三组百万冷读及全部后续请求 |
| S1–S5 | USB, 91-token prompts. Base twice, two drafts once, prefetch twice | USB 短测，基线两次、两步草稿一次、预读两次 |
| T1–T4 | USB base, USB elastic flag, NVMe elastic flag, NVMe auto threads | USB 基线、USB 弹性参数、NVMe 弹性参数、NVMe 自动线程 |
| T5–T8 | NVMe with 6, 8 or 12 threads, then a separate 32-swap test | NVMe 分别测试 6、8、12 线程，再单测交换上限 32 |
| P1–P3 | 32,587-token prefill at 1,024 / 1,536 / 2,048 plus follow-ups | 三档预填批量与相应续问 |

| Column | Meaning | 含义 |
|---|---|---|
| `run`, `phase` | Configuration and ordered request | 方案与请求阶段 |
| `input_tokens` | `cache_tokens + new_tokens` including chat formatting | 复用量加新输入量，含对话格式 |
| `prefill_ms`, `prefill_tps` | Engine prompt stage, new tokens per second | 引擎预填毫秒数与每秒新输入量 |
| `output_tokens`, `decode_ms`, `decode_tps` | Output count, engine time and rounded rate | 输出量、解码毫秒数与引擎报告速度 |
| `ttft_s`, `elapsed_s` | First token and total client time, seconds | 首字与客户端全程耗时，秒 |
| `finish` | Natural stop or output cap | 自然结束或达到输出上限 |
| `draft_accepted`, `draft_total` | Accepted and attempted speculation | 投机解码接受量与尝试量 |
| `vram_mib`, `ram_mib`, `commit_pct` | System-wide sampled peaks | 全机采样显存、物理内存及提交率峰值 |
| `marker_hits` | Correct named checkpoints out of three, otherwise blank | 三个预先指定标记的答对数，未测留空 |

Writing rates use only `continue`, `english`, `chinese`, `cn2` and `en2` within M1–M3. Pool tokens and milliseconds before dividing. Engine timing and displayed rates are rounded independently. The first-256 estimate in the narrative uses a separate stream measurement.

写作合并只统计 M1–M3 中上述五种长回答阶段。先把输出量和毫秒数分别求和，再做除法。引擎计时与显示速度分别舍入。正文前 256 个 token 的估计速度另用流式记录计算。

## [lookup.csv](lookup.csv) · 30 field comparisons / 30 项字段对照

Keep `id` as text to preserve leading zeros. `raw-a/b` and `lookup-a/b` compare the same six quantities. `blind` scores six units and six route IDs. `labels` scores three check types and three locations. `correct` is 1 for exact agreement between `expected` and `observed`. Missing IDs and maximum selection are reported separately in the notes.

将 `id` 当作文本读取以保留前导零。原生与辅助各核对六个数量，另有六个数量、六个路线号、三个检查项目、三个地点。`correct` 为 1 表示真值与回答完全相同。缺号和最大值核对另见调优记录。

## [harness.csv](harness.csv) · 24 agent steps / 24 个代理步骤

`run` maps to [H1–H6](../docs/harness.md). Each `step` is one engine request within an agent task. `duration_s` is a step duration, `ttft_ms` is measured in milliseconds. Sum output and decode time for the engine rate. Total task time also includes non-engine work, so use the independently recorded values in the report.

`run` 对应 [H1–H6](../docs/harness.zh-CN.md)。每个 `step` 是一次模型请求。`duration_s` 为单步秒数，`ttft_ms` 为首字毫秒数。按总输出和总解码时间计算引擎速度。任务全程还包括工具等其他工作，采用文档中独立记录的时间。

## Rebuild · 重新生成

```sh
python bench/verify.py
python bench/chart.py
```

| Input | Rows / 普通记录 | SHA-256 of UTF-8 input / 输入校验值 |
|---|---:|---|
| 258K | 5,179 | `0278df9719cf85da62e6e86207ed22604322a78a25ce1ff99942e9c8bdfc549d` |
| 1M | 20,976 | `95c33f4d439ed635a2c16c20218b19718eed490400fd4ef4d723ae31f314eba4` |

The verifier regenerates both inputs, checks the field-level reference values and recomputes the pooled rates. It cannot independently prove how fast another computer will run or reconstruct discarded raw transcripts.

核验脚本会重新生成两份输入、检查逐字段真值并复算合并速度。其他电脑的实际速度仍须单独测试，筛选后的数据也无法还原原始对话。
