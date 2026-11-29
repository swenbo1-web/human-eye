# 风持 016-R1 的实际接线

原版 BlenderMCP 2.3.4、私有普通 Blender GUI 和 App Server 已在两组打开同一份 003。实际 Python 回包核对了本格 input.blend、28,318 点网格、五种当前材质、八个功能 UV 通道及四张内嵌贴图。Windows 打开的图像路径和内嵌项原始拼写各自归档，归一后均解析到本格 native/textures 目录。当前副本无文本块、外部库或场景对象上的历史属性。

| 组别 | 真实客户端调用 | 墙钟 | 结果 |
| --- | ---: | ---: | --- |
| A | 3 | 12.247 秒 | 原生状态、实际文件与贴图读回、普通另存 |
| B | 4 | 7.776 秒 | 同样的三个原生调用，另取一张材质局部图 |

两组实际可见的原生四工具说明与 016 完全相同。B 的真实观察返回 288,624 字节合成图，由当前版本的三个机位渲染组成。对照观察前后的原生数组、对象状态和视图矩阵逐项一致。两组均另存隔离文件供独立重开，原输入字节相同。两个 App Job、普通 Blender 和私有端口均已回收。

首次预飞用时 20.417 秒，路径核对器未识别 Blender 在 Windows 返回的反斜杠，同一原始回包显示两组实际解析均正确。第二次用时 20.375 秒，A 完整成功，B 已正确取得 PNG 与版本，核对器随后在公开回包中索取只存在于私有 native 回执的布尔字段。保留两批原件及当时的脚本，第三次沿用已通过的 A，只复跑 B 并核对实际客户端和 native 回执，墙钟 7.891 秒。合格证据对应实际 A／B 共 7 次调用。三批模型投题均为零。

[第一次原件](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/runtime/preflight_001/RESULT.json) · [第二次原件](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/runtime/preflight_002/RESULT.json) · [合格回执](D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1/runtime/preflight_003/RESULT.json)
