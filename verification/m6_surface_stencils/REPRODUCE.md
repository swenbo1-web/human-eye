# 如何复核本轮记录

[研究结论](REPORT.md) · [推导](METHOD.md) · [声明在先的验收条件](EXIT.md) · [校验清单](EVIDENCE.json)

## 不打开场景

从当前目录执行，推荐 Windows x64、CPython 3.12.16、NumPy 2.3.5。不要启用 Python 优化模式。快速验收只需标准库。便携深查需要 NumPy。仅重算原图需 Pillow 13.0.0。整数证书无需优化器，离线重新寻找系数才会用到 SciPy。无网络、用户工程、运行中的插件、模型或远端服务依赖。

```powershell
python -IB -X utf8 gate.py
python -IB -X utf8 test_exit.py -v
python -IB -X utf8 gate.py --deep
```

第一行核对 Git 附带文件的摘要和收口字段。第三行从 [stencils.xz](stencils.xz) 在内存重放 117 份数值原件，复核数学证明、登记分母、测量收发、原形覆盖、动作、冷开读数、换线、原形拆分和反例。核对的是已发生的收发与决策正确性。没有把每一轮离线搜索再解一遍。完整几何接触、PNG 内容、当前文件系统与进程都不由便携数据推断。便携清单本身的信任起点是已固定的 Git 提交。

为了不再制造一套临时文件，数值复核包合并压缩了原始输出和重复收发。读取时会重新构造原 GZIP 并逐件核对原字节，若本机 deflate 实现不同而导致摘要不合，则需原环境或直接使用本机原件。不会自动放松到仅核对解压内容。文件 5,523,444 字节，原数值成员合计 45,411,449 字节。原图、完整网格及 Blender 工程保存在本地原件目录。

### 结束状态

```powershell
python -IB -X utf8 gate.py --require record
python -IB -X utf8 gate.py --require product
python -IB -X utf8 gate.py --require cleanup
```

- 记录完整可复核返回 0。即使有真实失败或被拦截的操作，保存失败和核实缺口仍然是有效的研究结果。
- 本次产品门要求返回 3。原生换线有反例，缺来源时会误动，尚未验证自然任务和外观。没有部署或编辑权。
- 本次清理门要求返回 4。自动审批拒绝了删除操作。NTFS 实际占用已减少，逻辑文件保留。清理回执记录当时状态，不代表未来磁盘状态。
- 文件缺失、字节改变、伪造通过结论或分母和数值不一致时，程序会报校验错误。不能将出错当作安全拒绝。校验器针对这次已封存的研究。不会给后续试验自动签发结论。

### 分段验算

```powershell
python -IB -X utf8 recheck.py --only theory
python -IB -X utf8 recheck.py --only read actions
python -IB -X utf8 recheck.py --only separate physical
python -IB -X utf8 boundaries.py
python -IB -X utf8 original_order.py
python -IB -X utf8 outcomes.py
```

- [audit_design.py](audit_design.py)、[audit_policy.py](audit_policy.py) 核实整数矩条件和匹配下界。7 条 [test_policy.py](test_policy.py) 包括恰取极值、轴上失效、无误差、离散扰动与非法入参。
- [judge.py](judge.py) 解析原始工作进程的输入输出和各题首尾位置，核对补量发生在提供中央读数之前。不同工作进程采用不同策略。这里做了数据流隔离，没有声称能抵抗具有相同操作系统权限的恶意代码。
- [ablation.py](ablation.py) 与 [challenge_score.py](challenge_score.py) 分别核验事后开发和单独测试。对照字段 original、fold、cone、blend、contour 依次是原方法、折角、法线、档位和缓冲。独立来源 adjusted、previous、signed_only、no_guard 分别是全部改进、原方法、两项角度改进和不补量。
- [native_audit.py](native_audit.py)、[switch_check.py](switch_check.py) 和 [original_order.py](original_order.py) 复算实际开关、原角序、真实换线和原形对角。原文件里实际拆面不同的四个案例绝不回填为成功。此处的全程界限于理想线性插值与另证的拆分误差。其余原生观测来自 0 到 1 的 17 档与第一次满量读取。
- [boundaries.py](boundaries.py) 检验有意造型、错读额外点、中间折角超限与两端同号中途换线。[test_exit.py](test_exit.py) 在内存改动一份评分拷贝，含 16 次负控和端点、奇异及内部极值检查。
- [outcomes.py](outcomes.py) 复核各臂实际坐标相同的子集、冷开计数与汇总。禁补量对照有 18 份动作未冷开，不借用其他动作的原生结论。

## 原机复核

本地运行根为 D 盘 HumanEye 下的 runs，子目录 `M6-SURFACE-STENCILS-001`。仓库只保留相对位置。原件清单 RAW_INVENTORY.json 共 199 个文件，172,620,980 字节，不含清单自身。该目录冻结，不在其中生成任何新文件。下式的 `$archive` 指向这个目录。图像可直接打开 VIEW.html。

```powershell
python -IB -X utf8 gate.py --raw $archive --deep
```

此命令核 199 件完整清单、原始密网格、整头接触、真实读回、开关原始数组、原形与角序及 18 张原图的逐像素描述量。查看此前的实机记录用 close_001/FOUR.json 与 source_audit_001/SOURCE.json。既有的两个整头工程和两组检验工程均由独立进程实际打开过。场景适配使用 Blender 5.2.1 LTS 工厂启动和禁用自动执行，只在研究副本、离线数值和独占工厂进程内工作。重开及原形拆面代码分别见 [reopen.py](reopen.py) 和 [cold_source.py](cold_source.py)。没有工具对用户正在使用的 Blender 发命令。

### 有意保留的负结果

- STATIC_CONTROL_FIRST.json 记有初次固定补点极值测试的旋向错误。修正后锁定测试。
- external_read_001/READ.json 保留独立来源实测，外部校验原条件 changed_cases == 0 失败。R3_HOLD.json 是事后形成的负结果索引，原断言堆栈没有另存文件。
- CLOSING_CHECKS.json 是清理后两条重放及四条单项复核的收发。CLEANUP_PLAN.json、CLEANUP.json、TOOL_ALLOCATION_BEFORE.json、TOOL_ALLOCATION_AFTER.json 和 RETAINED_PREVIOUS.json 记录归属、压缩前后、首次清理计数及历史清单。涉及校准目录绝对路径的原始记录仅本地保存。PROCESS.json 使用记录的 13 个 Blender 与 17 个数值进程的退出证明及进程、监听复核。没有操作用户及其他任务的进程。

本研究已结束。恢复作者有意细节与自动产品写入需要额外依据。所有结论都受此版本、本次观测和原始假设约束。
