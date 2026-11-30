# 桌面端复读与最小调用

本批复用 258dbad9 的隔离安装。验证器通过 Codex 0.152.1 的实际本机 app-server，加载临时项目中的 `human_eye_live`。该项目以固定生产启动器启动服务。隔离录线使用本机回环，把客户端的每条连接分别交给同一固定生产启动器。逐字节留存输入和输出，生产请求和回包沿原协议传输。

从已初始化的桌面后端连接，可用下列一条公开协议请求提交原开缝任务。把 `THREAD` 换成同一隔离项目创建的临时会话 ID。活动场景使用已绑定的 h13 副本。

~~~json
{"id":7,"method":"mcpServer/tool/call","params":{"threadId":"THREAD","server":"human_eye_live","tool":"human_eye_scene_observe","arguments":{"query":{"mode":"active_observation"},"task_instruction":"观察世界轴外包为104.055×60.551×15.967毫米的板件，检查它与负Z一侧最近的104.055×60.551×15.967毫米构件的表面间隙。尺寸容差为0.001毫米。"}}}
~~~

普通请求不需要面号、视角或内部模式。读取图像时使用实际桌面收据中的图块及对应路径。原图的帧身份、PNG 摘要和像素归属由同次回包绑定。附有定位图时，`focus_locator` 标出其内容块、当前主源面和原图身份。

本机批次根为 `D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001`。封存后的 `sealed/RAW_INDEX.json` 列出实际客户端、生产两端和 Blender 原始回执。源脚本在同目录原件中按原路径保存。此次唯一真实槽的原产物留在 `slots/main`，生产原图和当前定位原件从该槽的回包地址复读。

[整合候选](https://github.com/swenbo1-web/human-eye/commit/258dbad995f5d64b9e055c26918262be39829b8b) · [本批冻结计划](PLAN.md)


