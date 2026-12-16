# M6 当前稿单点复查

[本轮实测和限制](REPORT.md) · [已验证的同包调用示例](https://github.com/swenbo1-web/human-eye/blob/156fefd333141c0f79e88dffb4d61fd36233d1ee/verification/m4_m6_current_point_113/JOINT.md)

M4 从登记正脸上的指定区域给出零个或一个可复查主点。M6 在自己打开的同一 Blender 文档上，以正面和斜侧独立核实这个位置。输出只能证明当前表面。缺少历史对应、审美目标或编辑许可时，不能据此判断修复方向。

## 只读入口

可信宿主在现有生产服务的 `local_refine` 中启用独占的 `current_reference`。沿用 `session_id`、`workspace`、`input_blend`、`input_sha256`、`output_root`，`registration` 使用空对象。不得同时配置试修、历史求解或写权限。未启用的旧服务保持原工具目录。

当前登记只接受以下内容。

|字段|含义|
|---|---|
|`object_name`、`frame`、`units_m`|原对象名、整数帧与亚帧、每场景单位对应的米数|
|`geometry_sha256`、`appearance_sha256`|由拥有者在同一份文件上用 `mesh_read(obj).geometry()` 和 `local_refine_visual.context` 取得|
|`skin_material_slots`|允许复查的零基材质槽|
|`region_xyxy_px`|左上为原点的整数半开框，右、下边界除外|
|`views.front`、`views.oblique`|各自的 `full_resolution`、正交 `scale`、`world_camera` 和 `file`。文件固定 `path`、`bytes`、`sha256`，在私有工作区、交付目录之外|

仅限当前保存状态的一个静态网格、无外联、固定 Workbench、两台不同的正交相机、有效的两张等尺寸方形 PNG。顶点最多 16,384、三角最多 32,768，每张原图最多 4 MiB。入口核验字节及现场绑定，登记图及其来源由宿主负责。该配置不会授予任意文件访问。

同一个 `human_eye_local_refine` 工具先用 `{"op":"measure_current_reference_point","session_id":"<session>"}` 领取正脸原图。再向同一服务传相同两项以及 `photo_ref` 和 `pixel`。像素为连续的 `[x,y]`，不取整，不加半个像素。仅最新的 M6 图引用有效，旧引用和其他服务的图引用被拒绝。同一文件重新打开也应重新领图。

## 可信调用端

`human_eye_plugin.current_point_handoff.recheck_current_point` 接收原始字节。调用前由拥有者验证 M4 运行源、安装与登记，固定本次实际进程、端口、区域与两份回执的独立摘要。摘要来自受信的原始调用通道。不要让工具调用者自行提供文件地址、端口、回执或期望摘要。

```python
from human_eye_plugin.current_point_handoff import recheck_current_point

result = recheck_current_point(
    observation_bytes, live_bytes,
    observation_sha256=observed_digest, live_sha256=live_digest,
    host_port=owned_port, region_xyxy_px=region, session_id=registered_session,
    call_tool=call_m6, include_profile=False,
)
```

`call_m6(name, arguments)` 同步调用普通 MCP 的 `tools/call`，返回 JSON-RPC 的 `result`，包括真实图片块。仅将主点连续坐标送至 M6，M4 票据和面号不进入定位请求。无主点时不发 M6 请求。测得主点后对照文档代际、对象实例、网格与图像摘要、两视首层、顶点及面角顺序、重心和世界点。坐标不符或证据不足返回 `unknown`，不得改用框中心或邻近点填充。通信中断由宿主按未完成处理。

`include_profile=True` 只用于另列的五站复核。先证实主点，再对原截线上的另外四站逐站领图和复量。任何一站失败都不能签发完整结果。除中站外的结果均标作 `front_station`。这条路径不生成历史恢复建议。

## 可移植回归

从仓库根执行下列命令。使用 Python 3.11 以上版本、NumPy 和 Pillow。测试以临时合成数据运行，无需图形宿主、授权资产或在线服务。

```sh
python -IB -m unittest discover -s verification/m6_plugin_current_point_113 -v
```
