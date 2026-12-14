# 在 Windows 上复现部署

[首页](../README_CN.md) · [English](setup.md) · [测量方法](experiments.zh-CN.md)

## 详细软硬件配置

| 项目 | 实测机器 |
|---|---|
| 平台 | 联想 83JJ，Windows 11 家庭中文版 x64，10.0.26300 |
| CPU | Intel Core i7-13650HX，14 核，20 个逻辑处理器 |
| 物理内存 | 两条 12 GiB 记忆科技 Ramaxel DDR5 SO-DIMM，配置速率 4800 MT/s |
| 显卡 | NVIDIA GeForce RTX 4060 Laptop GPU，驱动报告 8,188 MiB，版本 617.14 |
| 驱动报告的功耗限制 | 默认 55 W，上限 140 W。本次未记录运行时实际功耗、频率和温度。 |
| 内置固态 | UMIS RPJYJ512MLR1QWY NVMe，标称 512 GB。最终放置权重、引擎和临时 KV。 |
| 外接固态 | LEGION PSSD，USB，约 1.024 TB。用于初始部署和迁移对照。 |
| 运行包 | Windows x64 NVIDIA CUDA 12，KVMem v0.20.poly2，带补丁的 PolyStrata v0.2.20-poly.13 |

[Qwen4 官方配置](https://huggingface.co/Qwen/Qwen4-35B-A3B/blob/main/config.json)给出 1,048,576 个位置。对话格式、已有回答、下一轮提问和生成内容都占用这个窗口。设备 KV 工作集按 token 计，主机与磁盘 KV 上限按字节计。引擎按需从分层存储中选取历史，因此完整读入之后仍需单独测量逐条查数能力。

## 找到同一套文件

在 [KVMem 发布页](https://github.com/kvmem/kvmem/releases/tag/v0.20.poly2)选 Windows NVIDIA **RTX 20/30/40** 版本，解压前按发布页提供的校验文件核对压缩包。此次 worker 的 SHA-256 为 `bbff0468076eaf7bb7a8ae96b1e8b1f06b160e68e026ba325ed99db74609be9a`。包内标明基础版本为 [PolyStrata 7c055a7](https://github.com/simplexai-labs/PolyStrata/blob/7c055a76967ea96006c82a996472f66daf0cad96/docs/models/qwen4.md)，另含 KVMem 补丁。

分别下载下面两个文件，放在同一权重目录，保留原名。第二个文件通过参数显式指定为 PLE。仅按 `00002` 后缀选择容易拿错版本。使用前请查阅源模型说明及使用条款。

1. [SC117 GSQ-RCO · IQ3_XXS · 15,537,914,144 bytes](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-GSQ-RCO-GGUF/blob/a2172b7ef252d1e0a0b533fe8dfb5d57c03cbc6f/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf)<br>
   `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf`<br>
   SHA-256 `8c10000e08a4c97def0fdddf0aeda3bb9c801c832eb256d56aee03c0b5e4b4f3`
2. [SC117 UD-Q4_K_XL · PLE IQ4_NL · 11,520,258,240 bytes](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF/blob/4506910f25535c114bb2139213518677e6c1335e/UD-Q4_K_XL/Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-00002-of-00002.gguf)<br>
   `Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-00002-of-00002.gguf`<br>
   SHA-256 `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4`

主权重约 14.47 GiB，PLE 约 10.73 GiB，合计 25.20 GiB。实测仅覆盖上述组合和对应 worker。该模型经过第三方修改，行为可能与官方原版有差异。

## 参数档位

| 方案 | 窗口 | GPU 工作集 / 生成预留 | 主机 KV MiB | 磁盘 KV MiB | 专家交换上限 | 评分聚合 |
|---|---:|---:|---:|---:|---:|---|
| A6 | 262,144 | 16,384 / 2,048 | 2,048 | 4,096 | auto | mean |
| M1 | 1,048,576 | 16,384 / 2,048 | 2,048 | 16,384 | auto | mean |
| M2 | 1,048,576 | 16,384 / 2,048 | 1,024 | 16,384 | 32 | mean |
| M3 | 1,048,576 | 16,384 / 2,048 | 1,024 | 16,384 | 32 | max |

[启动脚本](../scripts/poly2.ps1)中的公共参数如下。最后一行经过分隔符传给原生 worker。

```text
--backend cuda --kv-type q8_0 --prefill 1024 --max-tokens 1024
--thinking-mode off --concurrency 1 --retained-sessions 1
--cache-min-tokens 2048 --mtp-drafts 3 --vram-reserve-mib 512
-- --ple-gguf <PLE> --ple-direct --ram-experts-mib 2500
```

脚本在本进程内设置 `STRATA_QWEN4_PLE_AHEAD=1`、`STRATA_POLY_MIRROR=0`、`STRATA_KEEP_LEFTOVERS=1`。实测时请求预留 512 MiB 显存，前端将其提升到 640 MiB，worker 又为计算图和草稿增加 80 MiB，最终报告有效预留 720 MiB。自动专家交换数量随启动探测变化。

## 运行一次测试

请用空闲的测试机或单独的测试时段。复现 A6 或 1M 方案时，仓库、运行包和权重都放在同一块内置 NVMe。示例假设运行包、权重目录与仓库目录同级。运行包根目录应包含 `runtime`、`tools`、`workers` 和 `backends`。在仓库根目录运行 Windows PowerShell 5.1 或 PowerShell 7，准备好可从命令行调用的 NVIDIA 工具、Python 3.10+，M3 还需 Node.js 20+。

1. 先做[离线核验](../README_CN.md)。Plan 仅显示配置。Check 仅核对文件，可选完整哈希校验。计算哈希需要读约 25 GiB 数据，可能影响系统文件缓存。
2. 安装完模型和运行包后，为 1M 测试留出至少 6,700 MiB 空闲显存、21 GiB 磁盘空间。A6 检查 9 GiB 磁盘余量。还要在任务管理器查看系统提交量，M1 实测峰值超过 93%。请先结束不必要的高负载任务。公开版客户端不会在内存压力过高时自动中止。
3. 在第一个终端运行下面的命令。启动脚本导出本地分词器，通过运行包的配置预检后，前台启动只监听本机的服务。若存在其他 Strata worker 或端口被占用，脚本会拒绝启动。

```powershell
$bundle = (Resolve-Path ..\kvmem-v0.20.poly2).Path
$models = (Resolve-Path ..\weights).Path
.\scripts\poly2.ps1 -Action Plan -Profile M3
.\scripts\poly2.ps1 -Action Check -Bundle $bundle -Models $models -VerifyHashes
.\scripts\poly2.ps1 -Action Start -Profile M3 -Bundle $bundle -Models $models
```

4. 加载完成后，打开第二个终端。状态应显示 `Loaded` 为真、`Active` 为零。测试期间请勿让其他客户端使用该实例。实时复测会发送长请求，占用推理服务并改变其缓存。

```powershell
.\scripts\poly2.ps1 -Action Status
python bench/replay.py M3 --run
.\scripts\poly2.ps1 -Action Stop
```

需要其他档位时，把启动和复测两处 M3 同时改为 A6、M1 或 M2。只跑首轮可用 `python bench/replay.py M3 --run --cold-only`。再次测试前重启这个专用实例。客户端会核对窗口与缓存，但无法仅凭接口区分三种 1M 方案的全部参数，请先检查 Plan 输出。

公开脚本使用 `127.0.0.1:18212`，临时文件保存在 Git 忽略的 `artifacts/` 中。复现辅助检索时，Node 子进程先准备原文摘录再发送 HTTP 请求。原测试把这一步放在本地代理内部。两者引擎计时口径相同，公开脚本的客户端耗时不含这段本地准备时间。

## 排查问题

- **停止请求被拒绝**。先等当前请求完成。脚本会核对启动记录、监听进程、程序路径、专属日志参数、模型与空闲状态，卸载 worker 后才结束对应的测试前端。若启动记录丢失，等服务空闲后从原测试终端退出。避免按进程名批量结束。
- **内存或磁盘紧张**。安全结束测试，检查磁盘剩余空间及系统提交量，再尝试 A6。KV 临时文件保存注意力状态，可能涉及敏感内容。卸载完成后再清理对应的测试目录，避免分享本机设置或 KV 文件。
- **输入量不一致**。依次检查两片文件哈希、分词器、对话模板、思考模式和其他客户端。1M 冷读含可见输入 1,044,420 个 token 和格式 23 个 token。实际回答长度与截断会影响后续累计量。
- **查不到编号**。先查看原文行结构，保留前导零，核对分隔符与重号，再回到原文件查找。[Harness 示例](harness.zh-CN.md)记录了误用行首条件造成的失败。

公开脚本按实测配置重新整理。已用原测试输入、计时和命中行离线核验，尚未用这套公开封装重新跑完整 GPU 推理。
