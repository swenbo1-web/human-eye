# 整身轮廓观察与离线复算

## 当前生产入口

在已连接 Blender 的标准生产 MCP 中使用 `human_eye_scene_observe`。

```json
{"task_instruction":"请只读检查当前角色的整体形状，指出最值得近看的局部，给出能追溯到当前可见表面的依据。遮住或采样不足的地方请单独说明。","query":{"mode":"whole_shape_observe"},"include_image":false}
```

每个条目提供 `evidence_ref`，以及从已登记视向的像素中心取得的当前源面依据。用原视角、源三角、源多边形、三个原顶点行号、重心和场景世界坐标回查。`scene_units_to_m` 将 Blender 世界单位换算为米。遮挡和支持不足的视向单列。皱褶等自然变化可以得到复看建议，设计意图仍由建模者判断。

用同一服务、同代已签发引用续读。

```json
{"query":{"mode":"whole_shape_observe","evidence_ref":"<issued ref>"},"include_image":false}
```

本版本在可直接绑定当前源面行的单一主要可见网格上取证。两个同量级主体会返回未知。八个正交视向按高度 288 格加边距采样，Blender BVH 生成主体格，全场景首交用于证明少量稀疏记录。

## 离线复算

```powershell
python -m human_eye_plugin.contour_replay current.npz result.json --profile ranked
```

使用同一候选安装。在同次捕获的 NPZ 提供以下键。

- `world` 为 N×3 主体世界顶点。`triangles` 为 M×3 有序原三角。`polygon_by_triangle` 为每条三角的原多边形行号。
- `registered_views` 为生产 `registered_views` 形状的 JSON 字符串标量。支持 0、25、−25、90、−90、155、−155、180 八个索引。
- `depth_<yaw>` 为各视向主体首层深度格，落空用正无穷。`normal_<yaw>` 为同尺寸的 H×W×3 世界法向格。
- `foreground_world` 和 `foreground_triangles` 为同次显示中其他参加首交的几何。完整可见域确实只有主体时可使用 `--isolated-source`。

`legacy` 比较原单跨度，`wide` 比较加宽单跨度，`ranked` 使用与生产相同的多跨度提名、实际源面合并和排序。离线复算输出数值依据。实时证据引用从生产入口签发。

候选的 ranked 配置使用当前首层实测支持，区分已复核的跨视角可见性与来自同类线索的独立提名。完整排序诊断留在内部证据。

候选复算沿用同一生产拓扑规则。用当前有序三角保留真实连边；未焊接的重合顶点和非流形边不能提供路径。凹陷票必须由代表视角与其他实际提名共同覆盖。轮廓继续使用此前的独立方向规则。

本版 ranked 复算还检查原尺寸不合格响应内的紧凑峰，在固定名额中同时保留新增峰和普通提案。完整阶段账本仅在离线复算和内部宿主原包中查看。
