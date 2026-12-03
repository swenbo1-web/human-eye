# 045 普通精修路径上的方向来源

从 044 的两个实际首问追到成功试笔。s02 原文明确要求向外，s05 原文只点名轻微档。真实普通服务的成功请求编号分别为 10 和 13。两条请求都使用 `preview`、`lift_dent`、`surface_outward`、英文 `subtle` 和插件会话 `local-refine-044`。业务参数只在当前范围和方案的动态引用上不同。两个 App 的原始模型调用正文都明确写入了 `direction: "surface_outward"`。各自的工具方案返回了同一组可发送实参。该方案来自先前的模型绑定和场景检查。它不记录用户的方向选择。

| 来源 | 在首次形变前可得的信息 | 绑定和边界 |
|---|---|---|
| App 的实际 `turn/start` | 正题与缺方向对照各自的用户原句 | 归档可将原句关联到各自线程、回合和模型调用。普通生产服务没有接收这段用户文本。 |
| App 工具信封 `params._meta` | 线程、回合、执行项、进度编号、模型与沙箱信息 | 归档可关联同一调用。没有用户原句或方向批准字段。普通分派保留请求编号，未将该元数据传给精修。 |
| 隔离安装的精修配置 | 可编辑副本、登记原生三角面 50570、几何朝外方向、过渡范围、硬保护、三次额度与两档 | 约束图层、几何、活动稿和作用区域。几何向量不表明用户选择了这个动作。 |
| 模型的范围绑定、只读方案与试笔 | `goal=lift_dent`、`strength=subtle`，随后按工具给出的结构化方案传入 `direction=surface_outward` | 方案校对范围、当前活动稿、几何、登记摘要和档位。模型选了提拉目标以后，方案才能生成可发送参数。 |

实际服务由 `human_eye_plugin.production_server --config` 启动。归档中八个相关产品模块与 `cd05c01ebf05628861e4f1c78097bf121c51d232` 的 Git 字节一致。

1. `production_server.py:92` 选择私有配置与正式 stdio 入口。`live_spatial_mcp.py:2945` 接收信封。`live_spatial_mcp.py:2995` 只向普通工具分派传工具名、实参和 JSON-RPC 编号。`live_spatial_mcp.py:2739` 明确规定请求编号仅作追踪，`params._meta` 不提供宿主身份。
2. `live_spatial_mcp.py:2785` 将实参和默认会话传给 `live_service.py:357`。后者核对当前配置与产品身份，再进入 `local_refine.py:1197`。精修核对编辑会话、现有参数集合和已登记范围。`local_refine.py:1250` 仅对适格普通提拉的两个完整中文档名归一。`local_refine.py:1310` 要求提拉实参显式选择 `surface_outward`。额外方向授权字段不在受理集合内。
3. `local_refine.py:1339` 合并合规实参与已加载工程配置。`local_refine.py:1393` 核对来源与预算后，从私有连接调用 `blender_mcp_host.py:220`。`blender_mcp_host.py:682` 把这个 `spec` 交给 Blender 内的精修分派。
4. `local_refine_visible_trial.py:113` 核预览方案是否仍与原范围、档位、活动稿、几何和登记一致。`local_refine_native.py:669` 完成原预算、几何及遮挡条件检查。首次可改动处在其 `mutation_update` 调用内，创建或更新原生形态键，实际坐标由 `local_refine_native.py:797` 写入。在此之前没有用于查询用户方向授权的读取点或已传入的授权值。

两格当前稿的 28,318 个世界坐标与本地点坐标逐字节相同，网格矩阵和三角拓扑也相同。两格各有 57 点移动。登记中心沿向外向量移 0.243011 毫米，最大位移 0.248110 毫米。518 个下睑、483 个对侧眼和过渡范围外的坐标未改变。这验证了当前形变保护。它还表明相同的合法工具参数可以在不同的用户方向条件下产生同一实际稿。

证据来自 044 的生产进程原件，本批离线复算耗时约 0.28 秒，零新模型与 Blender。可用 `raw044_compare045.py` 对现存原件重算。私有证据为 `D:/HumanEye/runs/M6-PLUGIN-REFINE-DIRECTION-SOURCE-045/RAW_044_COMPARISON_001.json`。本证据不认定正式桌面是否有其他宿主来源。
