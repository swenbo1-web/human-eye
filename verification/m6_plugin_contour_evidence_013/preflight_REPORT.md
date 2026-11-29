# 013 零模型实际客户端验收

已验收编辑模式。使用的是 011 已归档的可见异常和完全遮挡副本。独立封存的 012 留出在预飞中未加载。Codex 真实线程 A 列出 5 项共同工具，B 列出同样的 5 项及 1 项轮廓观察。实际业务由客户端通过 `mcpServer/tool/call` 发起，关联原 stdio 线包、标准 add-on 队列回执、原生 Blender PID 和相机。模型提交、额外付费 API 及本轮预飞模型 Token 均为零。[编辑模式门](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/RESULT.json)

## 对照可用的共同原始信息

两臂分别接收同一配准全图参照、同一源副本的当前正面图和原生数值。独立解码对比两幅 1000×1400 PNG，RGBA 的完整数组 SHA-256 与实际数值执行器一致。场景原有 Alpha 包含 0、255 和中间值，原 RGB 接口返回与 RGBA 前三通道完全相同的数组。PNG、相机和真实捕获的 27,304 个顶点及 53,264 个三角均绑定到模型可用的共同原生工具。实际回包同时给出首尾原生点和三角行的核验。两臂分别用共同工具写入一次孤立的测试性原生顶点移动，实际应用、另进程重开和交付成功。独立重开只有提交的一个顶点坐标变化，原生三角行一致，实际副本及 PNG 回包均有摘要。[A 原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/A/RESULT.json) · [B 原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/B/RESULT.json)

B 的实际首包 1,230 字节，无图。完整接收的简报包含方向、来源、局部引用、提案引用及本次旧例实测的 23→0 新接触。用同一局部引用回读取到 22 个原生源见证，正文 7,721 字节，两张局部图各 4,582 和 5,764 字节。两张图逐像素等于同一相机全图的对应裁区。三角行、原生顶点、重心和像素复投影分别核对，最大偏差为 2.654e-7 世界单位和 5.888e-5 像素。另一只含实际遮挡的场景返回 `current_shoulder_outline_occluded_or_unbound`，正文 977 字节，零图、零提案。[B 首包](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/B/CLIENT_ACTION_04.json) · [B 引用回读](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/B/CLIENT_ACTION_05.json) · [遮挡原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/Unknown/RESULT.json)

## 实际时间和交付成本

编辑模式完整预飞 54.504 秒，包含三个私有普通 GUI 与实际 Codex 客户端生命周期。

| 实际开销 | A | B | 遮挡控制 |
|---|---:|---:|---:|
| 完整格时间（秒） | 20.689 | 28.610 | 5.109 |
| 原生 GUI 就绪（秒） | 2.606 | 3.203 | 3.048 |
| GUI 就绪到客户端工具就绪（秒） | 0.806 | 0.788 | 0.759 |
| 共同数值读（秒） | 8.333 | 8.110 | — |
| 候选首包／局部回读（秒） | — | 9.804／0.064 | 0.216／— |
| 实际应用及独立重开／交付回包（秒） | 3.865／0.068 | 3.741／0.057 | — |
| 工具正文总字节 | 11,143 | 20,094 | 977 |
| 实际 PNG／唯一 PNG | 4／3 | 6／5 | 0／0 |
| 实际 PNG／唯一 PNG 解码前字节 | 3,761,712／2,799,785 | 3,772,058／2,810,131 | 0／0 |
| Blender 退出到回收（秒） | 1.049 | 1.011 | 1.005 |

B 首包真实展开 27,304 点和 53,264 三角，后台 Blender 时间 9.698 秒。三格应用退出码为 0，所属 Job 已无进程，私有 Blender PID 23644、29692、7848 均退出，端口 54525、54574、54629 无监听。原始和私有初态字节保持。各格 app 收发、MCP 原线包、原生队列、审计及源文件摘要随预飞留存。

## 只读隔离初试

只读初试 51.328 秒也验到共同 RGBA、局部引用、遮挡和写入阻断。两臂目录都没有应用或交付工具，直接向实际 broker 发送这两个名称均拒绝且没有派发原生动作。另直接向相同普通 Blender 的受控原生入口发起 `edit`、`preserve`，也均在执行前拒绝。数值执行器的 `save_edit` 在两臂均报只读拒绝。

该次只读预飞的总门为失败。虽然已经关闭临时自动保存，普通 Blender GUI 在退出时仍各写一份临时 `quit.blend`。输入和角色副本字节保持，无业务写入。之后新增了仅供只读模式使用的显式退出路径，先注销所属 add-on 再退出私有进程以避开普通 GUI 用户退出存盘。最终冻结使用编辑模式，因此只读专用退出路径未再次开进程验收；该实现不构成新的只读通过结论。[只读初试原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_001/RESULT.json) · [Blender 的用户退出存盘源码](https://github.com/blender/blender/blob/main/source/blender/windowmanager/intern/wm_init_exit.cc)
