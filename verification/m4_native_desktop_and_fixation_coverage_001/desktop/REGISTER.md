# 在隔离项目登记 M4 原生观察

本次验收使用桌面随附的 Codex app-server，通过标准 MCP 工具直调连接器。测试客户端提交已登记的原图行列；没有启动对话模型或在图形界面点击像素。日常项目仍使用原登记。

## 登记与撤销

1. 选一个独占的临时项目，使用已有 e5bae5b6 启动器、其安装收据指定的 Python，以及自己控制的只读 Blender 会话。给这个会话分配单独的本机回环端口。先确认会话实际打开预期文件。
2. 从已核启动器的连接配置生成一份项目内副本。将状态及审计文件指向这个项目内部，保留固定安装根与 `expected_identity.source_sha256`，将 Blender 主机和端口指向独占回环。保留 `observe_on_prompt=false`。
3. 仅在隔离项目的 `.codex/config.toml` 添加以下表。用已接受的本机路径替换占位符。测试客户端另给子进程一个空白的私有 Codex 配置目录，并记录真实 `tools/list` 与调用轨迹。

```toml
[mcp_servers.human_eye_live]
command = "<安装收据指定的 Python>"
args = ["-I", "-B", "<固定 serve.py>", "--config", "<本项目的连接配置.json>"]
cwd = "<隔离项目绝对路径>"
enabled = true
startup_timeout_sec = 30
tool_timeout_sec = 65
```

4. 从该项目连接。先核普通目录中的 `human_eye_scene_observe`，再使用显式 `native_appearance`、`registered_frame_pick` 和 `source_region`。通过签发回包关联图块、原图尺寸、帧凭据和当前来源。换文档后从当前文档重新签发，并按当前原图重新选点。[原生观察公开参数与凭据寿命](https://github.com/swenbo1-web/human-eye/blob/9ba5cba34e8923b530aaefa8fccc80545bf9432e/verification/m4_active_observation_native_evidence_handoff_001/GUIDE.md)
5. 退出隔离客户端和它持有的服务，复读所需原图后移除本次添加的项目登记。若项目已有登记，先保存其原字节并在退出后还原该份文件。共享用户设置、既有项目登记、资产和已开的其他 Blender 会话保持只读。

## 合入范围

受测安装为 `e5bae5b6`，主线核对点为 `a566bb5b`，两者相隔 30 个提交。实际原生链由以下部分共同提供。该分支是本机隔离安装下的验收，主线交付仍需要单独评审。

- 公开校验和 MCP 交付。由 `query_policy.py`、`live_spatial_mcp.py` 和 `production_server.py` 承接观察模式、类型化图像与区域回包，登记项目级入口。
- 证据与寿命。由 `live_service.py`、`read_context.py`、`registered_frame_pick.py`、`source_region.py` 和 `source_region_oblique.py` 完成文档与捕获代绑定、首层归属、连续同点、离散复点及未知结果。
- 真实宿主。由 `native_appearance.py`、`blender_host.py`、`blender_mcp_host.py` 及 `scene_rendering.py` 获取、恢复和核验原生渲染、相机与显示。实际测试保留宿主原始数据和发送到桌面的生产回包。

建议主线候选只把「当前原生图的已知点 → 原生斜照或有证据的未知 → 文档切换拒绝与恢复」作为合入门，保留既有几何定焦和桌面契约。在干净构建上重跑公开目录、默认调用和项目登记还原，再对本批闭槽原件逐项比对。整身轮廓排名和额外获得候选的行为另按其证据评审。[主线与受测版本的源码比较](https://github.com/swenbo1-web/human-eye/compare/a566bb5b3b023cc4cea5188fc498f74fb6e04258...e5bae5b60f87202f16ea847e1425b4bd6bcba503)
