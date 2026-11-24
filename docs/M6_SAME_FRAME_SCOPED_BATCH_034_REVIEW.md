# M6 034 · 双区验证与普通入口缺口

固定交付 `42c4a6b0aa6f841ad5b3c3e44e0dcf971d1a9d53`。034 通过预定隔离门。保留 B 的单次双区候选，下一轮核对连接器错误处理和普通宿主上的净收益。[实施报告](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_same_frame_scoped_batch_034/REPORT.md)

- 独立核对 18 个提交文件和 1,438 份本机原件，共 91,248,985 字节。从 12 个正式槽复算完整工具回执中位 `983.668→668.569 ms`，配对缩短 **31.98%**，六轮全快；首区中位 `624.368→668.569 ms`，配对慢 **7.36%**，六轮全慢。含启动至正文和关闭全窗分别配对缩短 12.32% 和 9.43%。预飞、冷槽与主测合计 26 份普通业务回执通过。[六轮原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_same_frame_scoped_batch_034/private/runs/measure_01/RESULTS.json)
- 同帧高／低各取 262／174 面和 173／128 点，距离 0.14501953294680436／0.40625000327621974 m，规范 `[49114,0]`／`[46767,0]`。B 共用一次目标、参照采集和同一请求期限。A 第二次已经复用整网格，两臂真实 `to_mesh` 均为 2。B 的真实宿主业务从 2 次减到 1 次。双区内存、缓存、首区、全局源检查和固定退化情况按原验收范围保留。普通 MCP 的真实客户端在途取消未执行。
- A 第二次 RTT 359.46 ms，宿主 worker 336.76 ms，内层已记录的选择、指纹绑定和编码等约 21.41 ms。原 `owned_native.py` 在每个业务 RPC 两侧对整个场景做指纹和文件校验。同一助手上的简易读后 QA 自身 worker 阶段约 321–327 ms。该对照说明差额有明显的逐调用测试包装成分，无法作精细因果分摊，也不能将 31.98% 移植到普通宿主或模型用时。[原生测试入口](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_same_frame_scoped_batch_034/private/support/owned_native.py:342)
- 原生 C 两条实际完整回执 823.628 和 414.983 ms，分别在 B 中位的两侧，内部 36.408／21.032 ms。C 的数学验证覆盖完整 5,232 个三角对，适用域为经过证明的 Cube 和输入。本轮缺少同轮强原生的统计比较。[C 原件](/C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_same_frame_scoped_batch_034/private/c_runs/c_01/RESULTS.json)

## 新复现的连接器差异

独立读取冻结 B，并在 `BlenderMCPHost` 的 `_request` 返回处注入一个语义不合格的本地测试响应。原单区走 `HostTransportError`，调用 `_fail` 让连接器失效，后续尝试捕获未进入 transport。B 双区走 `ValueError` 拒绝当次响应，但连接器仍存活，先前单区 retained capture 字段仍在，随后调用进入 transport。此次未使用真实 TCP。尚未观察到无效事实发布，问题是双区未继承原有效传输后的契约校验错误处理。下一轮按原规则修正并用真实线包复验。[035 合同](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_SCOPED_BATCH_ENTRY_035_TASK.md)
