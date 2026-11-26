# 039 恢复执行方法

原 039 提交 `1799ca02ffe553604db65f8ddc19ae59d5d4a5e4` 和原始 87 件清单保持。恢复沿用 D48 冻结清单、24／23 分配和原停止门。普通实验父进程和 Worker 使用当前 Windows 令牌，固定 ETW 采集器独立接受 Windows 授权。采集器仅管理本批唯一命名的会话，单次采集至多 45 秒，总寿命至多 1200 秒。

- `recovery_run.py --qa recovery_01` 对两个已冻结调用实测 A／S1／S2 和故障回收。各 Worker 按冻结 lane 取首项。
- `recovery_experiment.py context` 核对原始证据、冻结完整归并、映射和门槛。
- `recovery_trace_client.py prepare` 封存采集器依赖。
- `recovery_experiment.py preflight` 将两个固定任务的真实 PID、TID 和原生 QPC 起止与原 ETL 对齐。物理核融合门先于性能。
- `recovery_experiment.py science` 要求实际预飞通过，按固定顺序从独立判定器逐槽取下一项。
- `recovery_trace_client.py exit` 关闭本批采集辅助器。

正式路径使用同一固定原 032。A 直接求解，S1／S2 使用同一原生 Windows spawn 入口及有界 IPC。每个 Worker 最多一项在途。在 T 内用 `freeze_merge.merge_results` 核对原顺序、等距组、覆盖、绑定、未决、精确距离和发布见证，计入校验、序列化与所有所属进程清理。

每槽采集启动、停止刷新及分析另计。共同采集设置覆盖整个 T，未从 T 人工扣除跟踪影响。使用原 Windows CSwitch 和线程生命周期记录，与同机实际 QueryPerformanceCounter 的任务区间对齐。采样资源另存 QPC 跨度和缺口，组峰值取同一次的各进程当前工作集。 [ETW 事件读取](https://learn.microsoft.com/en-us/windows/win32/etw/consuming-events) · [Windows QPC](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)
