# 075 独立复核与风持换眼前的同侧来源

075 通过只读预测实验的封存和复核。在两份独立扫描中，现有信息没有给出可以据以落笔的整片目标。风持新找到的同侧存档能提供另外一种证据。它记录了换眼前的表面，和现眼型存在真实的设计差异。

## 隐去健康中央的结果

规划侧重新核对实施提交 `c8b98c56830eb575c4f0ea1d9c5488bf71e1dda7`、全部 2,033 份原件（615,762,159 字节）、两套产品各 206 个已列源码与 Git 对象。18 笔有损或遮挡预测按键逐项等于揭晓前全部 30 笔的对应记录。用每份预测、当前实测、独立封存健康深度和面积权重重新计算。单位 U 是该头模双侧外眼角跨度。[独立复算](../verification/m6_held_out_skin_target_075_review/REVIEW.json) · [复算入口](../verification/m6_held_out_skin_target_075_review/audit.py)

| Artec 共同 222 个位置的面积加权 RMS（U） | 保持当前 | 对侧校正预测 | 两分量形状先验 |
| --- | ---: | ---: | ---: |
| 窄凹 | 0.003028 | 0.010254 | 0.020312 |
| 宽凹 | 0.006035 | 0.010261 | 0.020328 |

宽凹中心实际需要向外 0.01916 U，对侧给出 +0.01047 U，可能范围包含保持原位；轻量先验的名义方向向内。单用外环在两角色均无合格面积。Lee 的 285 个格位落在 68 个原生面，横、纵、平行线各 13、10、10 面。健康和换光数值一致，三十项确定落笔数为零。此批对“只看周边与对侧就能估出健康面”的支持到此为止，性能结论限于所测方法与样本。[原封存与独立揭晓](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/scored/scored_001/RESULTS.json)

从实际双视原生首层恢复风持 3,696 条核对。V21、052、068 在 7 毫米横线中央相对左眼多凹 0.765、0.307、0.274 毫米，整线差的 RMS 为 0.442、0.199、0.220 毫米。纵线目标侧 15/57 处可读，整片双侧共同合格 251/377。Lee 的一格实际模型在 19.169 秒实收两张 1440 像素原图和方法摘要，42.739 秒有据回答目标未定。服务原文 50,599 字符，实际输入留首尾各 20,000 字符，未完整送达的逐点资料不能计作模型依据。两条终答图片退出后独立解码通过。两臂通用回归原各 41/43，旧两项失败见原报告。[原工程序列](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_held_out_skin_target_075/REPORT.md) · [模型实收边界](D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/consumer/lee_perry_smith/app_formal_001/RETAINED_MEASUREMENTS.json)

## 风持同侧的补充原件

制作工程的 `mesh_uv_original.json` 保存原人物 27,560 点、28,442 个多边形、原生角及首套 UV。以 V18 移植映射和独立 Blender 实开 V21 核对，28,071 个保留面的有向顶点序列与旧档完全相同，25,749 个原顶点在本地坐标逐位一致；一个较晚新增的保留面在旧档没有对应。旧文件的 50,225 个 Blender 三角与 V04 备忘的原始三角数相符。只能把它定为移植前同一人物的实存表面，其具体制作小版本和审美认可度未确定。[原顶点与面](<D:/codex data/2026-09-22/fps-blender-models/work/mesh_uv_original.json>) · [移植面映射](<D:/codex data/2026-09-22/fps-blender-models/work/eye_symmetry_v18_topology.json>) · [原制作记录](<D:/codex data/2026-09-22/fps-blender-models/work/模型优化备忘_v18_archive.md>)

沿既有正面位置逐点打到旧几何，再从斜侧核同一旧面和交点，四条线各 57 个位置获得旧表面的两视首层。中心旧面 22871 属于后来删除的面，当前是重建过渡面 28842。它们在同一画面坐标的前后深度差为旧面在后 2.965 毫米，尚未证明同一组织点。沿左右与上下各取 7 毫米，用每条线自己的两端定零，能看到两个不同走势。[复算与原生出处](../verification/m6_held_out_skin_target_075_review/WIND_PRETRANSPLANT.json) · [同尺度横线图](../verification/m6_held_out_skin_target_075_review/WIND_SECTIONS.png)

| 同一个中心 | 换眼前同侧表面 | V21 可确证的目标皮肤 | 当前局限 |
| --- | --- | --- | --- |
| 横截 | 向外凸 0.111 毫米 | 向内凹 0.515 毫米 | 旧横线只有 3 个原面，且全部后来被替换 |
| 纵截 | 向内凹 0.751 毫米 | 当前纵线端点的目标层不齐 | 旧线跨 4 个原面，不能直接搬用坡度 |

这个实例支持在固定解剖边界上分别检查两个方向。横线的凹差和整体深度平移需要分开，换过眼型后直接贴回旧网格可能把中心推向相反方向。档中缺逐面材质号，旧 UV 和真实制作图能帮助确认皮肤与眼缘。网格密度限制了可辨折痕的宽度。现有实物仍是 052、068 两稿；本次独立复核只读取数据。

076 的任务是检验，保留当前睑缘、脸颊和姿态后，从同人旧面能迁移多少有用的曲面走势；具备合格来源时走完插件的实际试修。一个新增的对照头模已经在独立 Blender 打开，具 52 个实际形态键，眯眼和抬颊各有独立变化。仅把它作为受控表情对照，尚无修复结果。[076 实施合同](M6_PLUGIN_SAME_SIDE_SURFACE_TRANSFER_076_TASK.md) · [来源核验](../verification/m6_held_out_skin_target_075_review/EXPRESSION_SOURCE.json) · [Face Cap 作者来源](https://www.bannaflak.com/face-cap/documentation.html) · [Three.js 上游导入记录](https://github.com/mrdoob/three.js/pull/22514)
