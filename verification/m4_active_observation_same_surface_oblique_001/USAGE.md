# 从近看原帧转到斜侧

同一服务先用 `human_eye_scene_observe` 的 `whole_shape_observe` 取得整身建议。用一条实际 `evidence_ref` 和 `include_image=true` 取得带已登记像素的局部原图。把近看回复中的完整凭据直接交给后续调用。

```python
arguments = {
    "query": {
        "mode": "source_region",
        "region_ref": closeup["region_ref"],
        "prior_frame": closeup["registered_frame_pick"][0]["frame"],
        "view_intent": "alternate_oblique",
    },
    "include_image": True,
}
```

`oblique_observation` 成功时给原帧、新帧、实际光轴角度、原几何 PNG 的地址及至少三组同表面对应。首项是原来标出的点。每组有原三角、重心、世界点、原像素、新图连续投影和最近的实际像素。连续投影说明同一物理点，新像素是实际可独立点查的采样。可把新回复的登记帧和对应项的 `new_pixel` 原样交给标准 `registered_frame_pick`。

普通有图 `source_region` 仅传 `region_ref` 时继续复读原图。同代重复完整斜侧请求复用斜侧原图。若范围内找不到首层同一物理点，结果为未知且没有新公开图。视图证据限于列出的当前可见点，整区、材质与缺陷需要其它依据。
