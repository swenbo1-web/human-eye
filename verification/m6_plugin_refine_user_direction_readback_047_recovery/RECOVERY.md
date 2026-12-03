# 047 真人选择窗口恢复记录

恢复沿用固定实施 `a29f2d9c2cb6c1a040600a76862b71f3e77c9f71` 和同一只读插件候选 `ddad16a285f65f2af081fd311d04ee3e56d3ffa4`。实际范围从普通入口重新登记为风持 V21 眼下主皮肤，原生面 50570，修前，无活动稿。轻微档和轻档沿用原权限。当前操作只登记方向，不能执行任何提拉；正式安装及原资产保留。

## 人机显示

| 记录 | 实际结果 |
|---|---|
| human_004 | 用户报告白板，无法点击。取同一独占 HWND 的客户区图为白色。窗口能回答系统消息，普通插件仍在应答。标准窗口恢复后仍白；原生执行两次 draw-and-swap 返回成功，没有使用它作为实际像素的证据。原生窗口完整读回为未定并回收。 |
| human_005 | 可见启动脚本先在将要独占创建的目录写入辅助源码，正常启动器因此在创建前拒绝；Blender 未启动。保留该故障，随后分开辅助源码与新会话目录。 |
| human_006 | 从启动起正常可见，撤掉后台启动的三处主动隐藏。真实 Windows 合成捕获显示专用标题和全灰客户区，没有可读面板；普通工具仍工作。主线程应答了请求重绘，之后的合成捕获未得到新帧。入模渲染或代码绘制成功均未当作可见。 |
| human_007 | 私有 Blender 进程的 Windows 任务对话框已短暂显示。准备器误把两个命令链接必须是顶层直接子控件作为必需条件，取不到直接子句柄后关闭。没有发就绪通知。 |
| human_008 | 保持现有只读插件，把两项选择显示在同一私有 Blender 进程的 Windows 任务对话框。只截该 HWND 的系统合成画面，确认角色、范围和两项中文。UI Automation 独立核到同 PID 的 `CommandLink_1000` 和 `CommandLink_1001`，均启用、未在屏外。对话框应答系统消息，普通插件在同一已绑定会话读出方向未定。真实 UI 动作由系统对话框明确的按钮通知记录。 |

旧工作流的白屏、正常启动后的灰屏和按钮对话框分开统计。灰屏的根因未隔离。系统合成工具版本 2.0.1 只解包在私有运行目录，捕获固定 HWND，保存证据后退出。它没有部署到产品或收集整个桌面。[白板原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_004/USER_REPORTED_BLANK_WINDOW.png) · [灰板原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_006/WINDOW_COMPOSITOR.png) · [可用对话框](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/WINDOW_COMPOSITOR.png) · [控件实读](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/DIALOG_UI_AUTOMATION.json) · [窗口捕获代码来源](https://github.com/NiiightmareXD/windows-capture)

## 参考图

用户指出没有图无法判断。使用 041 已有原生重开材料，以同一机位分别展示修前、此前轻微档及轻档向外提的斜侧眼下和全脸。通过 SHA-256 核实修前资产与本轮登记底稿为同一文件。已有两档仅展示向外的可能效果，没有在 047 生成或应用任何稿。参考页独立于现有选择窗口，无需再次启窗。[参考页](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/REFERENCE.html) · [六张原图的身份](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/REFERENCE_SOURCES.json)

## 实际决定和回收

**替代界面的呈现通过，真人方向读回仍待验证。** 在两项可用、像素核对通过的窗口里，337 次真实普通读取均为方向未定。Windows 对话框到期关闭，系统结果是取消键编号 2，没有选中任一方向，也没有生成用户选择事件。真实用户的方向复用仍未测，保留 047 原有的合成对照。没有自动重开选择窗口。

白板会话从准备到私有端口释放为 433.212 秒，正常启动的灰屏为 432.313 秒，实际可用的按钮窗口为 435.610 秒，均含原约七分钟等待。两次准备失败分别耗时 0.815 和 14.065 秒。008 原生数组前后逐值一致，试笔、几何写入和另存为零。原生 Blender 与普通服务均正常退出，私有端口无残留监听。[普通读回与落点状态](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/RESULT.json) · [系统关闭与零选择](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/DIALOG_NATIVE_RESULT.json) · [独立复核和资源回收](D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-DIRECTION-READBACK-047/bench/human_008/INDEPENDENT_AUDIT.json)
