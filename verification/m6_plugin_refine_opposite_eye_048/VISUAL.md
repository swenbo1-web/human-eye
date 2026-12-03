# 风持双眼同尺度看稿

蓝框是用户指定的左眼下参照，橙框是核对的右眼下。三行依次为修前、轻微档、轻档。各图可单独打开并放大。

- [原材质正面](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/material_comparison.png)
- [中性表面正面](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/neutral_comparison.png)
- [中性表面左右对应斜视](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/neutral_oblique_comparison.png)
- [双眼在修前面部的位置](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/front_location.png)

正面沿用 021 登记的正交相机和 017 的原材质灯光设置。正交幅宽 112 毫米，输出 1440×1440，每格裁为同样大小，不镜像。中性正面用同一相机，设为均一灰色工作室光并关掉凹槽增强。两份中性斜视沿用已登记的左右斜角及同一个 118 毫米正交幅宽。图中的观察框取自已知对照位置，只用于展示；实际皮肤对应和有效范围使用独立登记。

右眼眼缘附近在原材质和中性图中都能看到有棱角的表面和交界，三稿中都存在。从图上无法把这些局部和其明暗单独归因给待量的主皮肤凹陷，眼缘及遮挡仍需随原生来源判断。两档外观在这组图上差别细微，毫米量测和是否值得保留各自独立。

[修前原始帧](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/before/) · [轻微档原始帧](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/subtle/) · [轻档原始帧](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/light/)。三个子目录都有实际 Blender 生成的全分辨率帧、去除存档路径文字的同像素 PNG 及相机回执。图表只做裁切、文字和边框，面部像素不重绘。

021 修前及 041 两份成品的字节摘要已核，逐份在独立后台 Blender 工厂模式打开私有副本。三个文件都有 28,318 个求值点，三角拓扑、矩阵和姿态一致。两份修后文件的可编辑原形态键权重均为 1。原 720×720 正面复算中，518,400 像素有 83 个变化，最大单通道相差一个 8 位级。三进程均正常退出，临时配置清除，实际系统读回无遗留进程。原件、私有输入副本均无字节变化。完整图像流程 15.572 秒，无模型、新笔触或 Blender 另存。[全链结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/RESULT.json) · [复现脚本](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_opposite_eye_048/render048.py)
