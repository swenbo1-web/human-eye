# 039恢复：原始调度区间独立融合

本模块只读已完成的ETL解析、原始记录、拓扑及任务账本，不启动跟踪、不请求提权、不访问活进程、不改亲和性。源代码为`recovery_verify_trace.py`；纯合成控制为`recovery_verify_trace_tests.py`。

调用：

```python
result = verify(parse_path, tasks_path, out_path)
```

或使用`--parse PATH --tasks PATH --output PATH`。输出必须位于本批`recovery/verify/`下的新文件。返回`status`、`qualified_real_dual_core`、`different_core_overlap_ns`和`longest_continuous_overlap_ns`；同时保留QPC整数、有理秒及所有区间的原始记录索引。A/S1只需证明其实际单线程运行；S2必须有两个独立PID/TID和正的异物理核运行重叠。未通过时不输出推算重叠值。

## 输入及证据门

`PARSE.json`使用采集端固定格式，保留`etl_ref`、`collector_ref`、`records_ref`、`switches_ref`、`threads_ref`和`topology_ref`的路径/字节/SHA-256。验证器独立核对：

- 绑定CLOSED来自正常停止的本批会话，post-StartTrace及pre-StopTrace的内部QPC窗口顺序正确；原ETL摘要、QPC频率及停止后会话不存在回执一致。
- ETL头确认原始QPC；ProcessTrace/CloseTrace成功，所有已登记header、buffer及collector损失字段为明确整数零，解析无错。没有把缺失损失数当零。
- 每个规范化事件回指完整原始记录；没有从完整原始流静默遗漏Thread/CSwitch记录。重新从80字节事件头解析QPC、provider、版本及opcode，从BufferContext解析原始逻辑CPU，从CSwitch载荷前8字节解析new/old nativeTID，从Thread载荷前8字节解析PID/TID。CSwitch的event-header发出者PID不参与目标线程归属。
- 原`GetLogicalProcessorInformationEx(RelationProcessorCore)`二进制被独立解读，要求此机实际六个物理核、每核两个逻辑兄弟、group0共12逻辑CPU。规范化映射必须与原二进制一致。

固定parser没有两个说明性别名时，验证器只在上述证据成立后在内存派生`guaranteed_active_interior`及`raw_context_switch_events`，并在结果记录派生依据，不修改已固定parser或原件。

`TASKS.json`要求`arm`为A/S1/S2，`clock`为同频率的原始QPC，任务含`task_id/worker_id/pid/tid/start_qpc/end_qpc`。每项`source_record={source_ref,line}`回指原EVENTS.jsonl实际一行。支持A的`accepted`、Worker的`completed`，原`lane`和nested `clock`的PID/TID/QPC/qpf须逐字段相等；没有把CPU采样、进程共存或亲和掩码转换为任务运行区间。

## 区间规则

每个逻辑CPU按原CSwitch状态链重建半开运行区间，后一条oldTID须等于前一条newTID。不能将CPU第一条CSwitch以前的未知状态向后倒填。所需线程必须在保证采集窗口内具有唯一实际ThreadStart/End，正确绑定PID/TID并覆盖任务求解区间。所需oldTID与未知CPU前缀相交时拒绝；无关CPU的未知前缀保留为未知，不构造运行时间。所需线程在本窗口出生，完整无损CSwitch流的每次运行必须由实际switch-in开始。

运行区间裁到实际任务起止；同一nativeTID或同一Worker不得出现正长度的同时运行。仅将不同Worker且不同物理核心的区间交集计入，SMT兄弟交集另列。对交集先求并集，再求总时长及最长连续时长，避免跨任务或迁移重复计时；端点接触本身不产生正重叠。所有并集片段保留任务、PID/TID、CPU/core和原switch-in/out记录索引。这里证明的是OS调度运行状态，未将周期采样当作原始切换事件。

## 合成控制

`recovery/verify/synthetic_01/RESULTS.json`保留29组控制：真实形状的事件头/载荷、SMT同核、只有进程时间共存、仅端点相碰、损失和缺损失数、解析失败、源事件遗漏、CPU链断裂、错误PID归属、缺ThreadStart/End、越过trace边界、同TID双CPU、不完整S2、重复任务、A/S1单线程通过，以及相邻任务重叠并集不重复累计。所有合成结果均显式`synthetic_only`且`qualified_real_dual_core=False`。

首版一项合成测试误修改无关idle行，原测试版本和原因保存在`synthetic_00/`；修正fixture索引后29/29通过，未启动实际跟踪或工作负载。
