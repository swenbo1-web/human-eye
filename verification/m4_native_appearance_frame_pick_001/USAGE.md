# 原生外观帧的公开调用

使用同一正常生产 `human_eye_scene_observe` 服务取得由当前 Blender 场景相机渲染的原图。第一批覆盖可核验的不透明求值网格、当前正交相机、场景原有材质和灯光。裁剪或混合可见性等超出支持域的情况会返回明确拒绝。

```json
{"query":{"mode":"native_appearance"},"include_image":true}
```

正文 `registered_frame_pick` 的行关联实际 MCP 原 PNG 图块，包含 `frame`、原图宽高和图块索引。`frames[0].image_path` 是同一张原 PNG 的本机地址。`image_sha256` 可用于核对本机文件和 MCP 图块。像素以原图左上角为原点，从零计数。缩放显示后的坐标换算到原图尺寸后使用该原图的行、列中心。在同一服务用这一行的实际三个帧凭据字段替换示例中的占位内容。

```json
{"query":{"mode":"registered_frame_pick","frame":{"image_ref":"<issued ref>","frame_identity":"<issued identity>","image_sha256":"<issued digest>"},"pixel":{"row":256,"column":256,"width":600,"height":600}},"include_image":false}
```

有可靠命中时，返回第一个受支持的不透明求值表面、当前对象实例、对象内源三角、正视深及世界点。背景和首层以后的可见性保持未知。登记点查只读取已签发图和当前首层几何，新增构图为零。变更后的旧帧会被拒绝，新的观察可签发当前帧。

把同一次点查返回的完整 `region_ref` 对象复制到以下请求，可读取同一当前源面和选区。这个纯观察请求适用于只有一个网格的场景和无测距参照的调用。带明确参照的原测距合同仍可按既有方式使用。

```javascript
{
  query: { mode: "source_region", region_ref: returnedRegionRef },
  include_image: false,
  response_detail: "full"
}
```

隔离安装及标准生产 CLI 与原候选一致。使用带 NumPy、Pillow 的独立 Python 安装候选 wheel，并以指向当前 Blender MCP 的独立配置启动。

```powershell
& '<isolated-python.exe>' -m pip install --no-index --no-deps '<candidate.whl>'
& '<isolated-python.exe>' -m human_eye_plugin.production_server --config '<isolated-live-config.json>'
```
