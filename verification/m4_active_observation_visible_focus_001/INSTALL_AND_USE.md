# 安装和使用主动观察候选

候选提供独立 Python wheel，本轮在 Windows 验证。建议在新的虚拟环境安装，已有项目可以继续使用原来的桌面安装。需要能访问当前 Blender 场景的本机 BlenderMCP 连接，以及可以写入的独立状态目录。

## 安装与启动

在 PowerShell 中按实际 wheel 所在位置填写路径。Python 依赖为 NumPy 2.0+ 和 Pillow 10.0+。

~~~powershell
py -m venv .venv-m4
$hePython = '.\.venv-m4\Scripts\python.exe'
& $hePython -m pip install 'C:\path\to\human_eye_spatial_plugin-9.7.2+m4activeobservationvisiblefocus001-py3-none-any.whl'
& $hePython -c "import human_eye_plugin; from pathlib import Path; print(Path(human_eye_plugin.__file__).resolve().parent.parent)"
~~~

把最后一条输出填入配置的 `project_root`。它必须包含受信的 `human_eye_plugin/blender_host.py`。使用自己的本机 BlenderMCP 端口，并将此配置保存在独立可写目录。

~~~json
{
  "schema_version": "1.0",
  "enabled": true,
  "observe_on_prompt": false,
  "project_root": "C:/path/to/.venv-m4/Lib/site-packages",
  "state_file": "m4-state.json",
  "audit_file": "m4-audit.jsonl",
  "blender": {"host": "127.0.0.1", "port": 9876, "timeout_s": 10}
}
~~~

在 MCP 客户端，把程序指向 `.venv-m4\Scripts\human-eye-mcp-server.exe`，参数为 `--config` 和上面文件的绝对路径。标准输入输出是 MCP JSON-RPC。客户端先执行 `initialize` 和 `tools/list`，再调用 `human_eye_scene_observe`。标准生产配置使用下面的公开参数。

## 发现、定焦与取证

下面表格给出工具 `arguments.query` 的写法。先用目录查找对象，再从当前回包取对象 ID 或唯一名称。例子中的目标、参照、面号和法向都应换成当前场景和任务的实际值。对象选择器只填 `id` 或 `name` 之一。

| 目标 | query 中的参数 |
| --- | --- |
| 概览 | `{"mode":"active_observation"}` |
| 目录发现 | `{"mode":"directory"}`，工具顶层用 `include_image:false`。适用于概览没有支持矩形区域的场景 |
| 自动定焦 | `{"mode":"active_observation","objects":[{"id":"TARGET"}],"focus":"auto"}` |
| 指定源面或法向 | 相同对象和模式，`"focus":{"source_triangle_index":0}` 或 `"focus":{"normal_world":[0,0,1]}` |
| 含参照的任务区域 | 相同对象和模式，`"focus":{"task_region":{"reference":{"id":"REFERENCE"}}}`。可选 `world_box_m` 使用世界米，选取三个顶点全在闭盒内的三角 |
| 整件最近表面定焦 | 相同对象和模式，`"focus":{"task_region":{"reference":{"id":"REFERENCE"},"relation":"nearest_surface"}}` |

用 `include_image:false` 只读事实。需要检查详细归属或计量时使用 `response_detail:"full"`。观察结果的 `facts.focus` 记录范围、源面和当帧采样，最近表面模式还返回有序距离与点对。实际是否有图以原 MCP 图块和 `frames` 为准。定焦 `complete` 表示达到了当帧目标源面证据阈值；完整表面可见性由它自己的字段给出。预算用完或证据不足时，应保留 `unknown` 和返回原因。

本机从与 `facts.focus.sample.image_ref` 相配的帧取 `image_path` 和 `image_sha256`，保持状态目录时，用原路径可在会话关闭后复读 PNG。原生 `image_ref` 用于关联同一回包的图像与证据；标准目录没有通用的按图像引用读取工具。几何选区的 `region_ref` 有当前捕获约束，只能交给声明接收它的几何入口。更换场景或捕获代后，先用当前观测重新发现和确认来源。



目录负责列出当前对象和 ID。普通装配由调用方根据任务指定目标和参照，可依据当前返回的尺寸、位置等信息。定焦需要补看时，插件决定第二个视角。

## 由几何任务选择焦点

在同一工具中给出任务原文和返回选项，例如。

~~~json
{
  "query": {"mode": "active_observation"},
  "task_instruction": "在水平板中，找出世界轴外包尺寸为2000×2000×0毫米的那块。观察它与世界负X侧外包为1000×11000×6000毫米的导轨之间最小的表面间隙。",
  "include_image": true,
  "response_detail": "full"
}
~~~

支持的条件包括世界轴外包尺寸、米和毫米、尺寸容差、水平板的实际投影占地、严格的世界轴一侧及最近真实表面。调用时用场景中的实际单位和条件。解析、角色选择、点对和图像均依赖当前捕获。对角色不唯一、无匹配、等距或无法判定的条件，查看返回中的原因再决定是否缩小问题。也可使用上面的显式筛选入口。

两句写法先明确筛选焦点，再用“它”把量测关系绑定到该焦点。多余或无法解释的限定会报告不支持。最大实际占地使用 XY 平面材料并集，保留中孔、重叠及同面积并列。补看受构图、扫描行和探点预算约束。密集投影可先检查少数内部行，实际深度与源面归属来自完整场景的交付帧。任务入口按当前几何选对象并沿既有主动观察取证。图中确认的源面可能只是目标的一部分。使用与当前帧相符的原 PNG 和采样锚判断具体范围。

## 打开当前已证实的目标定位

在具备当前 BlenderMCP 连接的自然任务中，可以省略 `response_detail` 和 `include_image`。下面的任务使用已知场景条件。

~~~json
{
  "query": {"mode": "active_observation"},
  "task_instruction": "观察世界轴外包为104.055×60.551×15.967毫米的板件，检查它与负Z一侧最近的104.055×60.551×15.967毫米构件的表面间隙。尺寸容差为0.001毫米。"
}
~~~

以 `human_eye_scene_observe` 为工具名发送上述参数。打开返回 JSON `frames[0].image_path` 查看原图。如果回包含有 `focus_locator`，从同一回包打开 `focus_locator.image_path` 查看辅助定位。其 `label` 标明高亮的是当前帧可见的主源三角像素，两个内容索引分别指向同次 MCP 回包中的原图和辅助图。`source_frame_identity` 与 `source_image_ref` 识别源帧。保持本次状态目录时，两个本机路径可以在关闭之后读取。

自然边界已经达到阈值时直接看原图。封闭、零样本和无图输入保留各自状态。定位用当前帧的可见归属，完整表面可见性的判断由相应证据字段给出。

也可以从 PowerShell 直接发三条 JSON-RPC 消息。先把示例配置保存为当前目录的 `m4-config.json`，并让本机 BlenderMCP 指向要观察的场景。

~~~powershell
$configPath = (Resolve-Path '.\m4-config.json').Path
$mcpProgram = (Resolve-Path '.\.venv-m4\Scripts\human-eye-mcp-server.exe').Path
$task = @{
    query = @{ mode = 'active_observation' }
    task_instruction = '观察世界轴外包为104.055×60.551×15.967毫米的板件，检查它与负Z一侧最近的104.055×60.551×15.967毫米构件的表面间隙。尺寸容差为0.001毫米。'
}
$messages = @(
    @{ jsonrpc = '2.0'; id = 1; method = 'initialize'; params = @{
        protocolVersion = '2025-03-26'; capabilities = @{};
        clientInfo = @{ name = 'visible-source-example'; version = '1' }
    } }
    @{ jsonrpc = '2.0'; id = 2; method = 'tools/list'; params = @{} }
    @{ jsonrpc = '2.0'; id = 3; method = 'tools/call'; params = @{
        name = 'human_eye_scene_observe'; arguments = $task
    } }
)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$response = $messages |
    ForEach-Object { ConvertTo-Json -InputObject $_ -Depth 15 -Compress } |
    & $mcpProgram --config $configPath |
    ForEach-Object { ConvertFrom-Json -InputObject $_ } |
    Where-Object id -eq 3
$result = ConvertFrom-Json -InputObject $response.result.content[0].text
if ($result.frames) { Get-Item -LiteralPath $result.frames[0].image_path }
if ($result.focus_locator) { Get-Item -LiteralPath $result.focus_locator.image_path }
~~~

命令结束后仍可打开列出的文件。
