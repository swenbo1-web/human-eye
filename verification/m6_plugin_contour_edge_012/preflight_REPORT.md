# 012 零模型客户端预飞

## 重开目录的修复

011 中应用对 `current_scene` 报告已连接，按线程查询的工具目录和资源均为空。012 首次带包诊断记录，Codex 0.152.1 发起 `initialize`（2025-06-18）、`notifications/initialized` 和 `tools/list`。第一份实际服务回包完整返回五项工具。按 010 的 2025-03-26 固定协议与显式 capability 重试，按线程目录仍为空。[011 失败原件](D:/HumanEye/runs/M6-PLUGIN-REFERENCE-CONTOUR-011/runtime/preflight_001/RESULT.json) · [012 首份实际旧协议线包](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_002/A/server/WIRE.jsonl) · [010 实际客户端目录](D:/HumanEye/runs/M6-PLUGIN-NEAREST-REPEATED-NAME-010/runtime/preflight_001/A/VISIBLE_CATALOG.json)

详细日志证实同一启动配置至少两次实例化。第一个进程完成初始化和列举，第二个进程在 `images.mkdir()` 遇到 WinError 183。修复将每个传输实例的启动与线包写到 `instances/<PID>`，真实工具业务仍由共享的独占所有权文件约束到第一个接到业务的合法进程。已存在的业务所有权不会移交给陌生进程。005 保留原 011 的 MCP 握手实际行为，修复只改进程输出作用域和业务归属。两臂各实测存在两个传输进程。[第二实例的实际错误](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_004/A/app_protocol/STDERR.bin:2492) · [成功的发送与回包](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_005/RESULT.json)

## 真实共享读取

使用 011 已知正常独占副本加同一全图参照。正式 012 留出未加载。两臂线程各实际取得完整目录和同一个图像资源，A 五项工具，B 多一项轮廓工具。客户端使用本机 Codex 公开的 `mcpServer/tool/call` 发起唯一一次 `blender_scene({"image":false})`。核对客户端输入与 MCP 原请求，客户端完整内容与服务实际回包一致，并绑定标准 Blender add-on 原生队列、所属 Blender PID、完整相机和源副本。每次读取发现八件场景对象和一个可见网格，实际展开该网格的八个包围盒角点。展开三角和渲染均为零。全部请求没有写入角色副本。模型回合、Token 和付费 API 调用均为零。

| 阶段 | A（秒） | B（秒） | 完整控制器（秒） |
|---|---:|---:|---:|
| 005 私有传输作用域，两臂原始端点 | 8.228 | 6.409 | 14.657 |
| 006 薄候选路由，两臂同一共享端点 | 5.720 | 8.680 | 14.417 |

005 的客户端读取耗时 0.158 和 0.179 秒，原生队列往返 0.131 和 0.138 秒，实际 Blender 取数 0.339 和 0.390 毫秒。006 共享客户端读取耗时 0.170 和 0.131 秒，原生队列往返 0.121 和 0.098 秒。数值仅用于诊断读链。[005 A 单次原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_005/A/RESULT.json) · [005 B 单次原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_005/B/RESULT.json) · [006 单独复验](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_006/RESULT.json)

两次通过的 A/B 均使用一个独占普通 GUI，应用控制器退出码 0、Windows Job 已无进程、两个管道读线程退出，Blender 回调成功停止原 add-on，GUI 退出码 0、私有端口无监听，原副本和隔离副本字节一致。Codex 管理的 broker 没有收到正常 EOF 收据，进程结论由所属 Job 和实际端口复核。006 启动在工程失败通知之前，仅调用共同的场景读取。新增候选正式回包、模型采用、修改和交付从该路由未运行。

001 在启动客户端前因控制器调用多传一个参数而失败，所建 GUI 已退出。002 保留原 011 握手的重现。003 保留固定 010 握手的负结果。004 仅打开客户端诊断定位第二次实例化，未发送业务。005、006 使用各自独立目录，无替换样本。[首次控制器原件](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_001/RESULT.json) · [固定握手负对照](D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012/runtime/preflight_003/RESULT.json)

005 的执行源码 SHA-256 为 `broker.py` 31945c362476f3b02f5646b6673003372da40e3fb848d14c195a541a2404b3d9，`preflight.py` 07f018007ca2dfed0c26adca06cfd1c01b9cc575401aeb93bd912f86d9d52a76。006 在同一传输实现上入口为 `broker_route.py` b6f8820bd27ec7f7d65127ce3879e96283bc98a53bb8118687ae4f3c6b3f60f5，信任侧 `broker_native.py` 5cfd432f830d0f86b8140bdd71f3f43b989b6f4cd29eb6163bac946ed0a87a76。
