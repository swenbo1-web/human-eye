# Human Eye · 人类之眼

Human Eye 把 Blender 当前场景里的空间问题转成可核查的答案。它可以量两个对象或指定面区之间的最短距离，给出世界坐标中的最近点和源三角，也可以选择观察方向，返回带像素归属的原图。

主动观察集成版提供六个标准 MCP 工具。它沿用桌面 Hook、最近物查询和带 032 回退的表面距离求解器。已登记项目可用 `human_eye_connection_status` 确认实际加载的版本，并用 `tools/list` 检查公开入口。历史桌面发行版 `9.7.2+k049final` 的身份和复现步骤见[版本记录](docs/PROGRESS.md)和[开发与测试](docs/DEVELOPMENT.md)。

| 要做的事 | 从这里开始 |
| --- | --- |
| 连接正在使用的 Blender | [Blender 接入](docs/BLENDER_INTEGRATION.md) |
| 配置 MCP、Hook 或检查已有桌面安装 | [Agent 接入](docs/AGENT_SETUP.md) · [安装版核对](docs/INSTALLED_RELEASE_ACTIVATION.md) |
| 了解选区、几何传输、精确量测与取景之间的关系 | [产品架构](docs/ARCHITECTURE_ANALYSIS.md) |
| 运行回归、构建可复现的 wheel | [开发与测试](docs/DEVELOPMENT.md) |
| 查下一步方向、定位专项实验 | [研发路线](docs/PRODUCT_ROADMAP.md) · [本机目录约定](docs/HUMAN_EYE_WORKSPACE.md) |

公开查询从 `human_eye_scene_observe` 进入。例如，对名字已知的两个对象求整件距离，可以提交下列工具参数。用当前场景的对象名替换示例值。回包给出距离是否有效、单位、点对及方向。

```json
{
  "include_image": false,
  "query": {
    "mode": "task",
    "objects": [{"name": "Part"}, {"name": "Reference"}],
    "requested_facts": ["surface_proximity"]
  }
}
```

`human_eye_surface_nearest` 可按当前对象名或 ID 查找与它表面最近的对象。`human_eye_arm_twist_observe` 提供手臂扭转观察。涉及实际动作时，`human_eye_transform` 和 `human_eye_clearance_segment` 使用各自的验证与执行协议。

### 按任务主动观察

在标准 `human_eye_scene_observe` 入口，用 `task_instruction` 描述目标的世界轴外包尺寸、参照物的尺寸和相对方位，以及要检查的表面间隙。下面是导轨验收场景的实际请求。产品从当前几何选择对象和观察方向。

```json
{
  "query": {"mode": "active_observation"},
  "task_instruction": "在水平板中，找出世界轴外包尺寸为2000×2000×0毫米的那块。观察它与世界负X侧外包为1000×11000×6000毫米的导轨之间最小的表面间隙。"
}
```

该场景选中 M21 与 M13，最近表面的间隙是 0.5 m。观察回包在 `facts.focus` 给出目标、参照、最近点及当前源三角。遇到遮挡时产品可在工作量上限内另选一个视角。对比度过低且有可验证目标像素时，同一次回包还提供 `focus_locator`，标明原图和同帧定位图的路径与图块索引。单帧证据仅覆盖实际采样到的表面。

如果任务表达超出支持范围，查看 `facts.task_focus.reason`。也可以用 `query.objects` 指定当前目标，在 `query.focus.task_region` 中指定 `reference` 并设置 `relation` 为 `nearest_surface`。回包的 `unknown` 表示这次观察尚未取得所需证据。[桌面集成验收及普通调用](https://github.com/swenbo1-web/human-eye/blob/605faeeb87c81e95e62b30fb895f964abc52e20f/verification/m4_active_observation_desktop_integration_001/REHEARSAL_READER.md)

### 从原图上的一个点换视复看

用 `human_eye_scene_observe` 发送 `{"query":{"mode":"native_appearance"},"include_image":true}`。在返回的 Blender 原图上选点，从同一回包的 `registered_frame_pick` 取 `frame`、`width` 和 `height`。像素从零开始，`row` 自上向下、`column` 自左向右。

使用 `query.mode="registered_frame_pick"`，传入原样的 `query.frame` 和 `query.pixel={row,column,width,height}`。设 `include_image=false` 可读到这个像素的首层表面。需要同点的原生斜照时，在同一请求加 `query.view_intent="alternate_oblique_native"` 并设 `include_image=true`。成功回包的 `oblique_observation` 给出连续世界点和新图像素，可用新帧凭据复点。若搜索的方向都受遮挡，回包保留原点证据并将斜视标为 `unknown`。

要继续检查该表面，在同一服务以 `query.mode="source_region"`、完整的 `query.region_ref` 和 `include_image=false` 读取最新区域。切换文档后请从新图选点。
