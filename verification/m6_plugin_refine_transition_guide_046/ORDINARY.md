# 046 普通入口与文件交付

两臂沿原隔离 Blender 的实际普通生产 stdio 服务使用 `human_eye_scene_observe` 和 `human_eye_local_refine`。从一次绑定取得当前面、登记层和保护范围，先读取稀疏目标，再试一次中档。原始工具回包和独立原生数组分开存。A 依原路径使用三个稀疏标点。两臂共同取得公开过渡线，B 的登记再把 `vertices` 和 `faces` 作为 `local_refine.transition_guide` 交给实际插件。每段是当前受允许皮肤的一条已登记原生边，配有原三角面。插件验证材质、可见和授权支撑，并保留原同一笔的标点、活动范围、总位移和峰值上限。公共行仅投影资产、登记、机位、稀疏标点及目标名，独立评分资料在普通进程之外。研究操作由操作者在自有副本完成。[实际运行程序](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_transition_guide_046/run046.py)

文件交付使用同一选稿的 `review_ref` 与 `preview_ref`。先从普通回包取得同机位原图和新稿，完成保护检查才保存。重开以原操作身份进行，第二次读取得到同一文件和已有独立验证，写盘不重复。另外两个进程独立重开未修和已存文件，逐项比对原生局部及世界坐标、三角和矩阵。具名形态键重开时权重为 1，切 0 后核对未修，恢复为 1 后核对选稿。普通成功保存会结清活动范围，所以另设独占的普通撤回控制，一格只发一次试笔且不写文件。安全负例按各自冻结输入运行，缺线、真正的标点冲突、错误材质、真实遮挡、外部改变姿态、陈旧稿、正常和仅照明分别留结果。[独立负例操作](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_refine_transition_guide_046/controls046.py)

## 旧 Face 普通原法确实重现

在 027 公共输入上，044 产品源码 `cd05c01ebf05628861e4f1c78097bf121c51d232` 的修前、实际试稿与形态键摘要与 027 的独立重开逐位相同。实机移动 144 点，三角受影响 340，峰值 0.738800 mm，实际总位移 24.015054 mm。两组硬保护和圈外点的坐标无变化，独立原生数组未发现倒向或退化三角。普通保护复核、六张同稿前后原图、真实文件和同操作身份重开均存在。普通 13 个响应耗时合计 18.916 秒，接收 6,139,522 字节。含准备、宿主回收和独立重开的原全窗 29.486 秒。首次控制器汇总在关闭后把旧的原生数组读取接口误当成含 `local` 字段，留下初始失败；用同一原有文件中真实存在的原生数组补核，额外离线 75.5 ms。未重启 Blender 或补试笔。[旧例真实原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/baseline_001/face) · [关闭后复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/baseline_001/face/OFFLINE_RECHECK.json)

同一原件的重开数组显示，与变形面相邻且坐标固定的 324 个角点法线均有数值差，峰值 2.678°。睑缘 396 个角点和对侧 6,960 个角点法线无变。原斜侧及全脸同机位彩图记录像素差，图差可能同时受形体、明暗或遮挡影响。[旧例外观与法线](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/baseline_001/face/APPEARANCE_OFFLINE.json)

## 新受控 Face 冻结输入的第一次普通执行

v002 的 A 完成了真实试稿、取图、实际保存和两态新进程原生复核。三个标点均有普通实测读回。移动 146 点、344 张三角，实际总位移 16.789284 mm，峰值 0.534814 mm。硬保护和圈外坐标无变化。13 个普通请求接收 6,148,288 字节，普通流程窗口 15.554 秒，完整窗口 27.697 秒。使用此份原件作受控比较，对旧 Face 的结果继续单列。[v002 A 的单格结果](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_001/A/RESULT.json) · [已验证 A 文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_001/A/delivery/lift-selected-046.blend)

首次 B 在实际生产 stdio 初始化阶段拒绝。仅发了 `initialize`，收到零字节，业务和试笔均为零。原 subprocess 退出码 2，实际 stderr 为 `local_refine_blender_source_limit`，自有 Blender 正常回收。A 的原生执行模块为 128,287 字节，初版 B 为 132,466 字节，超过当时已经存在的 131,072 字节单模块上限。初版新增模块尚未登记到真实 Blender 原生加载清单。两项为普通路径装载问题，初版及真实失败均保留，A 无需重跑。[首次真实 B 拒绝](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_001/B/ordinary/STDERR.txt)

## 恢复后 B 的同一普通任务

恢复版 `3522e7331f75543e0914b8f1ea847a48b3ecbb5a` 移出新辅助函数并为新模块补登记，保留原单文件上限和本轮算法。B 在同一冻结 v002 接受一次普通中档，实际保存并独立重开。移动 134 点、336 张三角，总位移 16.787220 mm，峰值 0.534814 mm。重开数组确认两臂修前点和姿态一致，A/B 九个标点角坐标逐位相同，B 的十二个导引顶点等于修前。A 已移动这些导引顶点中的十一点。两者三个重心位置实际轴向位移分别对应 0.531568、0.309834、0.375066 mm。B 无硬保护坐标和圈外误动。固定且邻接动面的 378 个角点出现法线差，最大约 1.585°，两个硬保护组未出现法线变化。独立面积评分另计。[真实 B 回执](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_bundle_recovery_001/B/RESULT.json) · [同源公共数组复算](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/PUBLIC_NATIVE_PAIR_001.json) · [可编辑 B 文件](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_pair_bundle_recovery_001/B/delivery/lift-selected-046.blend)

B 的 13 个普通响应共接收 6,154,532 字节，含准备和清理的完整窗 30.229 秒。初版失败另计 5.588 秒，两个窗口保留。A/B 各一格，原试验只比较此次真实工程成本。

## 真实负例和独占撤回

| B 检查 | 普通原生结果 | 包含准备和清理 |
| --- | --- | ---: |
| 缺线 | 拒绝并保持 | 10.818 s |
| 导引与实际标点角相交 | 拒绝并保持 | 12.090 s |
| 导引原生面单独改成其他材质层 | 拒绝并保持 | 13.551 s |
| 真实前景圆片遮挡导引且未遮中心或标点 | 写前拒绝，未暂时写入 | 10.411 s |
| 绑定后外部切换真实场景帧 | 拒绝，恢复测试帧后原几何和键相同 | 10.469 s |
| 同资产旧试稿引用 | 拒绝并保持 | 10.559 s |
| 正常皮肤 | 原标点皆在容差内，保持 | 10.026 s |
| 同正常皮肤只换灯光 | 原标点皆在容差内，保持 | 10.877 s |
| 原普通撤回 | 从一次真实试笔恢复全部原生坐标和形态键状态 | 22.198 s |

九格全窗 112.743 秒。八个负例均有六个普通请求，独占撤回有十个。九格均无输出 Blend 文件。独立补核覆盖十三格的自有进程收尾，查无仍在运行的原进程。保留首次 PowerShell 汇总的列表分组错误，直接使用已有过程回执补核。首次 B 的非零启动退出单列。[安全与撤回原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/controlled_safety_001/RESULT.json) · [收尾补核](D:/HumanEye/runs/M6-PLUGIN-REFINE-TRANSITION-GUIDE-046/engineering/OWNER_RESOURCE_RECHECK_002.json)
