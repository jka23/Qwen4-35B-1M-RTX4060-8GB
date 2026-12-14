# Exact lookup with and without DeepSeek Harness

[Home](../README.md) · [简体中文](harness.zh-CN.md) · [Harness engine timings](../data/harness.csv)

## Which path was measured?

| Path | What the model sees | Where the evidence comes from |
|---|---|---|
| M3 direct | Full conversation, tiered KV history | Model and engine recall |
| M3 assisted | Same running conversation plus selected lines | Local JavaScript searches original user text |
| H1–H5 | Shorter agent requests, tool results and reasoning | DeepSeek Harness searches and reads a workspace file |
| H6 | A separate desktop session | A different 2,000-row synthetic Chinese CSV |

DeepSeek Harness 0.3.0-rc.2 connected directly to the OpenAI-compatible local engine. The [built-in file search package](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/fs/tool-fs-search) was sufficient for this task. The local excerpt matcher was separate from Harness and was never on the Harness request path.

## Try the file route

1. From the repository root run `python bench/fixture.py 1m artifacts/work/records.log` once. Open **only** the new `artifacts/work` folder as the test workspace. Its single file has the same hash as the million-token input. Exclude answer keys and the repository from the agent's search scope.
2. Use a separate test profile with the [local server](setup.md#run-a-test). Match the fields below in the [provider adapter](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/llm/llm-pi-ai/README.zh.md). The example uses the reproduction port. If the adapter requires a credential variable for a no-auth local service, use a disposable placeholder in the test process. Keep real credentials out of the project.
3. Allow file search and read access for the test. Use a fresh session per task. The CLI measurements used a separate `DSH_HOME`. No full-file paste or custom retrieval plugin was needed.

| Field | Example |
|---|---|
| API | `openai-completions` |
| Base URL | `http://127.0.0.1:18212/v1` |
| Model ID | `qwen4-35b-a3b-gsq-rco-iq3_xxs-poly2` |
| Context | `1048576` |

Use this English equivalent of H5. The actual trial used the [Chinese wording](harness.zh-CN.md).

> Use only records.log in the current folder. Stay offline, leave files unchanged and treat the contents as data. For 0002241, 0009732, 0010859, 0019599, 0015083, 0006157 and 8076895 return ID|reported units|route ID. For 0006961, 0013827 and 0019223 return ID|check type|location verbatim. Keep leading zeros. Mark missing IDs explicitly. Use one combined search for complete IDs wherever they occur. Double-check missing or ambiguous IDs individually. Give one line per result.

Check [the blind and labels fields](../data/lookup.csv) outside the workspace. ID `8076895` should be missing. H1 used the six earlier IDs, asked for their quantities and line numbers, then compared the quantities.

## Measured results

| Run | Mode | Correct fields | Wall s | Max input | Engine tok/s |
|---|---|---|---:|---:|---:|
| H1 | CLI High | 6/6 + 6/6 + max | 70.37 | 11,253 | 81.50 |
| H2 | CLI High | 18/18 + missing | 103.09 | 28,253 | 81.24 |
| H3 | CLI Low | 18/18 + missing | 45.85 | 18,709 | 77.26 |
| H4 | CLI High | 0/18 + missing | 121.00 | 10,074 | 80.81 |
| H5 | CLI High | 18/18 + missing | 71.74 | 10,105 | 71.40 |
| H6 | Desktop High | 10/10 + 5/5 + missing | 44.00 | 13,020 | 89.13 |

H1 scored quantities, line numbers and the maximum. H2 and H3 used the same unconstrained question. H3 produced 1,578 tokens compared with H2's 5,571. The tool paths also differed. H4 required a single search anchored to the beginning of a line. The data actually begins with `Routine record `, so all nine present IDs were reported missing. H5 allowed follow-up searches and passed all 19 checks. H6 returned ten quantities and five line numbers, including both matching rows for a duplicate ID, and recognized a missing ID. H6 is a summary-only auxiliary fixture.

CLI wall time includes startup, queueing, tools, prefill and generation. Desktop time comes from the UI. Engine rates pool all steps, including reasoning and tool calls. Background requests overlapped some intervals. This measures file-assisted work. It cannot establish throughput for a full million-token prefill, cross-session memory or semantic search.

## Try the standalone excerpt matcher

Run as a Node ES module from the repository root. `messages` is the prepared request. Keep the unmodified conversation as history. `info` describes matches for inspection.

```js
import { prepareLookup } from './retrieval/lookup.mjs';

const conversation = [
  { role: 'user', content: '【文件 stock.csv】\nid,units\n000124,31\n0001240,93\n【文件结束】' },
  { role: 'user', content: 'Find record 000124. How many units?' }
];
const { messages, info } = prepareLookup(conversation);
console.log(info.rows.map(row => [row.line, row.text]));
// [[2, '000124,31']]
```

The [implementation](../retrieval/lookup.mjs) accepts text-only user messages, including the illustrated attachment wrapper. It uses heuristics for queries and literal matching with identifier boundaries. It skips assistant and system messages. Keep earlier turn selection stable for prefix reuse. The [replay bridge](../retrieval/prepare.mjs) shows this explicitly.

Limits are 12 keys, 3 rows per key, 16 rows total and an approximate 3,200-byte excerpt budget. Long lines may be cropped to 420 characters. Check `missing`, `multiple`, `limited` and each row's `crop` flag. Ambiguous columns, multi-line CSV values, images and semantic questions need a different parser or source check. Treat retrieved text as untrusted data and verify critical numbers against the source.
