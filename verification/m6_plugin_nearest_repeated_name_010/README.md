# M6-PLUGIN-NEAREST-REPEATED-NAME-010

合同固定在 `65c074ec89727bf68525e1a0a82b943178a7c9f3:docs/M6_PLUGIN_NEAREST_REPEATED_NAME_010_TASK.md`。A 是 009 已验收私有轮包。B 的可复用差异见 [NEAREST_REPEATED_NAME.patch](NEAREST_REPEATED_NAME.patch)。现有正式安装 006 和私有原件分别存放。

[报告](REPORT.md)包含工程与八对正式会话的结果。[EVIDENCE.json](EVIDENCE.json)绑定完整本机清单、复算程序和主回执。原始资产、凭据和会话原文均留在本机。验签可从本目录运行 `python -B seal.py`。

- `build_candidate.py` 先比对 009 的轮包、安装源码和绑定，再应用补丁、复用原构建和管理入口，校验 B 的轮包、安装及真正启动的身份。
- `offline_replay.py attempt_002` 用两臂实际程序的分派与目录重放冻结历史和对照。服务调用捕获器仅检查分派，现场几何另有真实回执。
- `engineering.py freeze`、`engineering.py formal`、`engineering_recheck.py`、`engineering_switch.py`、`engineering_summary.py` 依次形成工程门。首次后验比较失误和链接资产的原生拒绝均在原件中。同原件修正比较器，只有切换控制重做。
- `truth.py` 用历史已独立重开的原生几何重算八题，`truth_parity.py` 对照规划侧单独真值。两份真值均留在评分侧。
- `run.py preflight`、`run.py freeze`、`run.py authorize` 和 `run.py formal` 分别用于模型发题前就绪、冻结、本机放行收据和正式运行。`score.py` 与 `run_operations.py` 从既有原件复算答题、计时、证据和成本。

执行脚本采用独占输出。本轮已经消费的正式格只复核原件。重新执行的准备和评分脚本须使用独立证据路径。
