# 046 复核　同样的提拉量让受控 Face 的超差面积缩小

**决定。** 保留这一个 Face 样本的工程成果。两种方法都修掉了大部分已知凹陷。给出一段应当接回原皮肤走势的线以后，插件把尚未达到目标的面积进一步缩小。旧岩屹资料缺少当时可提供的过渡线和一致的可编辑表面，雷彻、Yunhex 的旧区域缺少足量未标缺陷。跨角色和真实风持的外观效果仍待验证。该算法在这项结论上收口。

## 成品究竟改了多少

从两份实际另存后重开的 Blender 网格独立重建了评分范围，去掉三个输入标点、过渡线及其直接关联的面，余下 206 面、140 点，面积 95.160 平方毫米。面积按同一份独立目标表面计算。从原始三维坐标核实，本样本的全部偏差沿同一世界坐标轴，因此既可在每个三角形上积分整体误差，也可用直线与三角形的交点直接计算超过 0.105 毫米的面积。[复算程序](../verification/m6_transition_guide_046_review/review046.py) · [独立结果](../verification/m6_transition_guide_046_review/RESULTS.json)

| 未标区域 | 修前 | 原三点提拉 | 同样三点加过渡线 |
| --- | ---: | ---: | ---: |
| 面积加权均方根误差，毫米 | 0.158858 | 0.039272 | 0.034053 |
| 超过容差的面积，平方毫米 | 27.9287 | 1.5938 | 0.3076 |
| 欠填／过冲的超差点 | 42／0 | 4／3 | 0／2 |
| 整笔实际总位移，毫米 | 0 | 16.7893 | 16.7872 |

两份稿的单点峰值均为 0.534814 毫米，三个指定点均达标。加线后，超差面积额外缩小 **1.2861 平方毫米**，155 个面更接近目标，43 个面变差。整体误差额外减小 **0.005219 毫米**。本夹具重复读回完全一致。若沿用旧 027 每态 ±0.003 毫米的保守误差，整体误差的差别小于两态合计的 0.006 毫米，超差面积仍至少减少 0.8075 平方毫米。旧 Face 回归与这次有新过渡线的受控浅凹分别留档，不能把两个样本的修前误差串起来。[评分范围](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/private_scoring/face_frozen_001/PRIVATE_SCORE_FREEZE.json)

## 保护和照片能证明什么

下睑、对侧眼和许可范围外坐标保持，两种方法的普通回执在当前姿态均通过接触与翻面检查。在可写区域中，原本与目标完全一致的点仍有 55／43 个被轻微移动，最大 0.05370／0.04201 毫米。九个保护与撤回对照已逐一复核原生数组。两份文件均能通过形态键还原到修前，再恢复到所选稿。两臂普通客户端各收到六张实图。[原方法成品](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_001/A/delivery/lift-selected-046.blend) · [加过渡线成品](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_bundle_recovery_001/B/delivery/lift-selected-046.blend)

在过渡线两侧各一毫米内，两种成品的斜侧和全脸实际照片，最强颜色差均只有 1/255。斜侧整张图最大 2/255。这里没有用户外观评分。完整过程各计 27.70／30.23 秒，手工选线的时间未单独记录。线和凹陷共用一份事先约定的造型意图。数据支持插件执行给定线的能力，从自然照片判断该在哪里接回正常皮肤仍是开放问题。[原方法斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_001/A/photos/target_angle_preview.png) · [加线后斜侧](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_bundle_recovery_001/B/photos/target_angle_preview.png)

固定实施提交 `d4feaf988b92b6427614dc9b98fdc28a9b8ace81`。独立校验原件 1,613 份，共 264,105,329 字节。规划侧首次将汇总字段读作 `metrics`，核对原文件后改为 `surface`，从同一批原生数组重新计算。仅复算本机原件，未新增模型或试笔。下一个可独立解决的问题是 044 已实际发生的方向误解，由普通插件读回用户对当前部位的选择。[实施交接](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_transition_guide_046/HANDOFF.md) · [047 只读验证](M6_PLUGIN_REFINE_USER_DIRECTION_READBACK_047_TASK.md)
