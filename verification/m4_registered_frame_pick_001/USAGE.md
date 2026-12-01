# 用原图坐标反查当前首层源面

## 隔离安装

使用已准备好 NumPy、Pillow 和 Blender 连接配置的独立 Python 环境。安装同一封存 wheel，然后用常规生产入口启动。配置文件采用现有 `schema_version: "1.0"`，其中 `blender.host` 和 `blender.port` 指向当前 Blender MCP。为这个会话指定独立的 `state_file` 和 `audit_file`。

```powershell
& '<isolated-python.exe>' -m pip install --no-index --no-deps '<candidate.whl>'
& '<isolated-python.exe>' -m human_eye_plugin.production_server --config '<isolated-live-config.json>'
```

## 从原图反查

在同一个正常生产 `human_eye_scene_observe` 进程里先取得原图。例如，先观察公开场景中已确认名称的对象并请求自动取景。

```json
{"query":{"mode":"active_observation","objects":[{"name":"Box"}],"focus":"auto"}}
```

在回包的 `registered_frame_pick` 中定位实际原图对应行。`native_content_block_index` 指向该 PNG 图块，正文固定在索引 0。保持同一服务，复制该行的 `frame` 对象及其宽高。以下三段字符串需替换为该行的原值，像素以原图左上角为原点，先填行再填列，均从 0 开始。缩放后的位置需先还原到原图坐标。

```json
{"query":{"mode":"registered_frame_pick","frame":{"image_ref":"<issued image_ref>","frame_identity":"<issued frame_identity>","image_sha256":"<issued image_sha256>"},"pixel":{"row":256,"column":256,"width":512,"height":512}}}
```

请求默认只读文本，也可以明确传 `include_image:false`。命中时返回当前首层对象实例、对象内求值三角、光栅保存的视深、该采样点的近似世界坐标以及常规 `region_ref`。回包附原帧正交相机矩阵、显示和场景绑定。虚拟正交相机由当前源几何和实际观察策略生成。点查重新核对同一显示和有序求值几何，读取同一 PNG 和 NPZ，不构造新图。背景、后层面和整片可见性分别保留未知。

`source_region` 可通过返回的 `region_ref` 和另一个当前参照对象复查；补看可用原有定焦入口，需明确合法目标。定位图、过期帧、跨帧凭据、PNG 或数组缺失以及源几何或显示变更会被拒绝。只有原始图回包提供登记项时才可查；局部采集或旧的未证明显示参与的全场图仍照旧交付。
