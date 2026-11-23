# M3 032 · 工作预算内的 BVH 候选发布前验收

批次 `M3-BVH-WORK-CREDIT-INTEGRATION-032`。接收 M6 031 固定证据 `4dd499edec4fceceadd13d4fe3ecfef144008bb5`，只做一次受控发布候选的接入验收。算法固定，无新排序、阈值或数值调整。[独立移交记录](/C:/Users/Administrator/.codex/worktrees/1212/hefe/docs/M6_BVH_WORK_CREDIT_031_REVIEW.md)

## 候选基线和实际启动

- 候选从独立产品基线 `ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6` 组装。它已包含 M3 的 `cee6fe78a65c1534361228641743aa83d6d72b61`，两者原 `surface_proximity.py` 的 blob 均为 `e357a3b524cde950ee73d10df5f52e82903bfff1`。在基线上依序应用原 029 D 补丁和 031 G 补丁，产品差异仅 `human_eye_plugin/surface_proximity.py`，候选内核 SHA-256 必须为 `df3b00d1facd0048b101b189fbd811009eb99fd23d74dcffd2246dbb15dd9c89`。031 的 F 只作历史性能比较。用隔离工作目录和新候选引用封存，正式安装、现行配置、旧实施树和竞争分支保持。
- 用固定基线的 `verification/build_candidate_release.py` 和原候选安装方式制作 A/G 发布工件，隔离 `.human-eye/releases/...`、依赖和测试配置。具体参考 `2b3c8c2811c018ab8eda5e7c21b2bc51a442fa10` 的 `verification/m1_m2_source_region_scoped_measurement_001/install/`。从实际受控 launcher `target_runtime_entry.py` 走 identity 和 serve 到普通 stdio，再连自己隔离的 Blender 回环服务。核对 wheel/runtime manifest、源字节、执行解释器、worker、原生绑定和冷／延迟导入。记录 Windows 包装器和受控 launcher 各自的实际运行范围。所有管理命令仅指向隔离配置，正式切换和真实 Hook 激活留给后续明确的发布决定。

## 最小产品验收矩阵

- 固定普通双物体测距、`surface_nearest` 排序、带 `spatial_relation`／闭壳关系的复合请求、公开 `source_region_measurement` 无图入口、现有 `surface_scan` BASE／REPEAT／EDIT。分别复用 031 旋转装配、复合与独立重例，2b3c8c281 的原有两组闭盒输入，以及 028 的 24 件实际装配。对照 A/G 的公共事实、原生关联、规范距离和点对、未知、全场扫描覆盖、缓存命中和编辑后的失效，区分普通响应和已验证的内部源面证据。查询以各自既有公开合同为准。只在独占测试副本做既有 EDIT 控制。
- 直接以实际安装的 A/G 内核复核 031 两个预算反例和一个旧未知对照。同一绝对期限和协作检查点，已过期时只发原终态。先核实基线是否真的支持客户端运行中取消。若已支持，测试实际中止后的后继 ping。若未支持，记录接口能力和未运行项，按原支持的协作取消验收。
- 使用独立重例的真实受控工具入口测六轮平衡 A/G 暖请求，须每次重新进入几何，缓存对照单列。固定门为配对中位至少缩短 10%、至少 5/6 轮更快。用 031 轻例做六轮同入口配对，暖中位退化不超过 5%，保留所有慢轮。三轮独立重例冷启动到完整回执和关闭，记录完整发布入口开销。其它入口以产品等价为主，计时如实上报，阶段开销分列。统一固定运行版本。

提交候选源码引用、可校验发布包、隔离配置启动方式、结果和原件清单，列出可用回退候选。通过就收口本算法线并提供正式部署判断资料。任一资格失败以证据和原基线收口，独立复核再决定是否是可修的接入问题。保持模型、训练、付费和部署均为零。使用本对话自己的 Agent Learning 句柄。向 `local/01a1d986-24a4-73f1-9689-6845d1f01ef3` 主动回报一次 `cycle_id=M3-BVH-WORK-CREDIT-INTEGRATION-032`、固定提交、通过、失败、未运行及去留，然后结束本批。
