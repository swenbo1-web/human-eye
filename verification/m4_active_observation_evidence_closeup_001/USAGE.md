# 从整身建议近看同一表面

在同一个已连接的生产服务中调用 `human_eye_scene_observe`。先按现有整身入口读取建议。

```json
{"task_instruction":"请只读检查当前角色的整体形状，指出最值得近看的局部，给出能追溯到当前可见表面的依据。遮住或采样不足的地方请单独说明。","query":{"mode":"whole_shape_observe"},"include_image":false}
```

从实际返回的 `candidates` 选择一项，只携带它原样签发的 `evidence_ref`。显式请求有图。

```json
{"query":{"mode":"whole_shape_observe","evidence_ref":"<本次返回的实际凭据>"},"include_image":true}
```

回复的 `evidence_closeup` 标出 `original_geometric_raster`、原 PNG 的内容块和本机路径，并给同帧的行、列、图幅、源三角、帧和采样尺度。行列从 0 开始。用格点归属复看已验证表面。这个 PNG 是几何原图。区域几何含最初候选中已验证首交采样的三角行。整处变化、其它视角、材质外观和编辑权限各有各自的证据范围。

继续使用标准入口。将返回的整个 `region_ref` 对象原样交给现有 `source_region`，不要裁掉其中字段。

```python
arguments = {
    "query": {"mode": "source_region", "region_ref": closeup_result["region_ref"]},
    "include_image": True,
}
```

如仅要复读旧文字，原 `whole_shape_observe` 凭据请求继续用 `include_image=false`。当前显示、场景或证据发行状态变化后，旧视觉凭据可能失效。此时按新的整身扫描取得新的凭据。受挡方向只在原首包的 `visibility_unknown_regions` 中作为未知记录。没有签发正面依据的行不能请求近看。
