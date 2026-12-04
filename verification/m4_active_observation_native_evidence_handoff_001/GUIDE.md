# 从 Blender 原生照片复核当前表面

适用生产版本为 `9.7.2+m4precaprecess001`，提交 `e5bae5b6`。在已连接当前 Blender 会话的标准 MCP 目录中使用 `human_eye_scene_observe`。验收实例使用 `--paired-closeup` 和 `--whole-shape-first-look`。下述显式原生照、登记帧点查及换视沿用同一观察工具。图上坐标来自实际送达的原图。本批使用产品支持的正交原相机与原场景渲染设置。[生产目录契约](https://github.com/swenbo1-web/human-eye/blob/e5bae5b60f87202f16ea847e1425b4bd6bcba503/human_eye_plugin/live_spatial_mcp.py)

## 标准调用

1. **签发父图。** 调用 `query.mode=native_appearance`，让生产服务从当前相机签发宿主原生外观图。读取 MCP 回包 `content` 中 JSON 文本块。其 `registered_frame_pick` 是数组，其中每项给出完整 `frame`、`width`、`height`、`view_name` 与 `native_content_block_index`。图块索引零起算，指向同一回包的 `content` 元素。将登记帧和实际查看的 `image/png` 图块相互绑定。帧元数据和本机原图路径在同一帧记录的 `frames` 项内；若父图来自默认首眼的原生回退，路径记录可在 `native_first_look.frames` 内。
2. **选原图像素。** 用该帧的原始尺寸，不用缩放后的界面尺寸。左上角为零，`row` 向下、`column` 向右，坐标是整数像素。复制该项的 `frame` 三字段 `image_ref`、`image_sha256`、`frame_identity`。先用普通 `registered_frame_pick`，`include_image=false`。当 `status=observed` 时读取 `hit.source_triangle_index`、`hit.point_world_m`、`hit.depth_m` 和完整 `region_ref`。归属是该像素当前显示的首层。
3. **请求原生斜照。** 从同一父图、同一像素发起 `registered_frame_pick`，加 `view_intent=alternate_oblique_native` 和 `include_image=true`。服务在有界角域选择换视机位。用下表判读实际分支。
4. **复点与复读。** 成功时可用 `new_frame` 加 `new_pixel` 做一次普通无图点查。用当前回包最外层的完整 `region_ref` 调 `source_region` 无图复读。临时取景和恢复可变更捕获修订，斜照回包最外层的区域引用可比 `oblique_observation.prior_pick.region_ref` 更新。复读后核对同一实例、有序几何和源三角。完整区域对象原样传递，包含 `schema`、`document_epoch`、`host_id`、`instance_id`、`capture_generation`、`ordered_geometry_sha256`、`source_triangle_indices`、`region_id`。[原生换视与区域续读实现](https://github.com/swenbo1-web/human-eye/blob/e5bae5b60f87202f16ea847e1425b4bd6bcba503/human_eye_plugin/live_service.py)

以下为相同公开工具的实参形状。代码中的 `client` 是已连接的 MCP 客户端，`row`、`column` 是使用者在父图上选定的原图坐标。

```js
const observe = args => client.callTool({
  name: "human_eye_scene_observe", arguments: args
})
const body = reply => {
  const json = reply.content.find(block => block.type === "text")
  if (!json) throw new Error("回包缺少证据文本")
  const value = JSON.parse(json.text)
  if (reply.isError) throw new Error(value.error ?? "观察请求失败")
  return value
}

const parent = await observe({
  query: {mode: "native_appearance"}, include_image: true, response_detail: "full"
})
const card = body(parent).registered_frame_pick[0]
const photo = parent.content[card.native_content_block_index]
if (photo?.type !== "image" || photo.mimeType !== "image/png") {
  throw new Error("登记凭据未关联原生 PNG 图块")
}
const {frame, width, height} = card
if (![row, column].every(Number.isInteger) ||
    row < 0 || column < 0 || row >= height || column >= width) {
  throw new Error("像素须落在原图整数坐标范围内")
}
const pixel = {row, column, width, height}
const query = {mode: "registered_frame_pick", frame, pixel}

const firstReply = await observe({query, include_image: false, response_detail: "full"})
const first = body(firstReply)
if (first.status !== "observed") throw new Error(first.reason ?? "原点首层未证实")
const sideReply = await observe({
  query: {...query, view_intent: "alternate_oblique_native"},
  include_image: true, response_detail: "full"
})
const side = body(sideReply)
const proof = side.oblique_observation
if (proof?.status === "observed_same_surface" && proof.image_kind === "original_native_appearance") {
  const obliquePhoto = sideReply.content[proof.image_block_index]
  if (obliquePhoto?.type !== "image" || obliquePhoto.mimeType !== "image/png") {
    throw new Error("斜侧帧缺少对应的原生 PNG 图块")
  }
  const witness = proof.correspondences[0]
  const repick = await observe({
    query: {mode: "registered_frame_pick", frame: proof.new_frame, pixel: witness.new_pixel},
    include_image: false, response_detail: "full"
  })
}
if (side.region_ref) {
  const readback = await observe({
    query: {mode: "source_region", region_ref: side.region_ref},
    include_image: false, response_detail: "full"
  })
}
```

| 实际回包 | 使用方式 |
| --- | --- |
| `oblique_observation.status=observed_same_surface`、`image_kind=original_native_appearance` | 读取 `new_frame`、`image_block_index`、`local_image_path`。`correspondences[0]` 包含共同连续世界点、源三角、重心坐标、原像素、新相机连续投影以及可复点的 `new_pixel`。离散取点在新相机较近的像素中心，连续世界点和像素中心的射线交点分别核验。 |
| `oblique_observation.status=unknown` | 保留原因和 `prior_frame`、`prior_pixel`、`prior_local_image_path`。若原点已证，可保留 `prior_pick` 与当前 `region_ref`；背景无首层和区域。换视未知时没有新帧及同点证明。只有实际射线核到更近遮挡时，才把相关机位记为受挡。 |
| 帧绑定损坏或过期，或区域代发生变化 | 用真实当前有效的帧或区域再次读。若斜图或区域已过期，回到同服务仍有效的已登记父图重新点查，取得新斜图或引用。父图本身失效、执行进程改变或场景换代时，先重新签发当前父图，并在该原图重新选像素。 |

## 交接范围

把本机 PNG 路径、对应该帧的摘要与原始尺寸、实际相机、当前文档与捕获代、显示身份、源三角行和完整区域对象联系起来。闭槽时复读图片验证是原来送达的 PNG。图片可复读与引用在服务内可使用是两项验证。当前源行基于 Blender 求值结果，换文档、捕获或实例时重新取证。同一 PNG 摘要也可出现在不同帧，帧身份及显示来源须分别核对。

`alternate_oblique_native` 的成功图是 Blender 宿主的真实外观照。以 `alternate_oblique` 请求的几何图可支持受适用条件约束的同点验证。源面标记图是从几何证据派生的显示辅助。把当前可见首层、后层未知和完整面可见性分别写下。已证明的范围跟随实际射线和采样。M6 可据此复看或提出下一笔只读观察；执行权限、材质成因和缺陷判断需要各自依据。[历史引用寿命实测](https://github.com/swenbo1-web/human-eye/blob/206ef2a251282f80170e81772fc9d72b0e73ec38/verification/m4_active_observation_native_reference_control_001/INDEPENDENT_REVIEW.md)

## 四种定位条件分别计量

| 起点 | 已核证据与边界 |
| --- | --- |
| 给定正确源面或有效区域 | 当前目录提供 `active_observation` 的显式 `focus.source_triangle_index`，以及携带完整 `region_ref` 的 `source_region` 续读。历史 `e98ad951` 的显式给面装配验收中，首选命中且交付图达到任务像素门槛为 4/4。较早桌面集成版 `ac87d89c` 的开缝／封闭几何图区分了实际命中和预算内未知。本批仅对指点成功或保留原点的返回验证区域续读。[显式给面实测](https://github.com/swenbo1-web/human-eye/blob/a687a7d64cd0adc7bc703ad038af1fb413f12e98/verification/m4_directed_focus_assembly_holdout_001/REPORT.md) · [桌面几何图复核](https://github.com/swenbo1-web/human-eye/blob/0b3feb79c3d1706fe90ff23fe0e86754e342b1a5/verification/m4_active_observation_desktop_observe_001/INDEPENDENT_REVIEW.md) |
| 在登记的原图上指点 | 本批用 `e5bae5b6`、当前签发帧及已揭示像素直接调用。两个正式样本的实测结果、原图和引用边界见同批证据。历史 `3b1ecf8c` 孔板验收使用的是几何斜视，正面有首层且有界换视未知。[历史孔板复核](https://github.com/swenbo1-web/human-eye/blob/46f25f3f5ae984be315bd55896464e0fea4af3b3/verification/m4_active_observation_empty_sequencer_aperture_001/INDEPENDENT_REVIEW.md) |
| 只给自然语言部位 | 主线 `a566bb5b` 的任务书实例中，两条部位描述直接入主动观察返回 `unsupported_instruction`。历史消费者能先看图再选择实际工具，在同一角色两种显示条件的独审中，E（`792a79c8`）和 F（`77544bb7`）均给出指定部位的两视同点 2/2，交齐原生双图为 E 0/2、F 2/2。报告适用于该角色与任务，材料和机位受独立验证。[历史部位任务独审](https://github.com/swenbo1-web/human-eye/blob/b0a4451c55e14d125aa4eea8b76067afba0f5139/verification/m4_active_observation_named_surface_appearance_001/INDEPENDENT_REVIEW.md) |
| 完全不给位置 | 当前 `e5bae5b6` 的已装首眼可发扫视候选及 `evidence_ref`，后续 `whole_shape_observe` 携该引用和 `view_intent=native_appearance` 可回到当前首层。技术证据和变化召回独立计数。已经独审的三处形变在首图和固定中心近图首次选点均为 0/3。同物体两侧对应的离线方法找回 0/3，已收口。[已装首眼与原生近图独审](https://github.com/swenbo1-web/human-eye/blob/af913b65877202ef533d715340f38b1d73fc1348/verification/m4_active_observation_precap_recess_support_001/INDEPENDENT_REVIEW.md) · [局部近图材料独审](https://github.com/swenbo1-web/human-eye/blob/a253f866cca295b50bfb5625012c587db3f7b3c8/verification/m4_active_observation_first_fixation_native_context_recovery_001/INDEPENDENT_REVIEW.md) · [整件对应独审](https://github.com/swenbo1-web/human-eye/blob/3fa44ef7be901c40d81abb6e77714e73cb636264/verification/m4_active_observation_same_object_counterpart_001/INDEPENDENT_REVIEW.md) |
