# 在同一 Blender 读取登记曲面

本页针对 `602c4062e` 的隔离候选。默认服务没有启用 `reference_strip`。可信宿主预先绑定安装、登记图对及当前只读副本。业务方只输入连续坐标。约定见 [v1 合同](../m4_m6_reference_observation_112/CONTRACT.json)。

## 一次性交接

1. 操作者从本机可信登记获得配对清单、登记文件、安装索引、请求合同、解释器和 [读取器](reader.py) 的绝对路径、文件字节和 SHA-256。双端应先按 [采集方法](../m4_m6_reference_observation_112/capture.py) 核全量原角序、网格、材质、场景与相机。使用 [prepare.py](prepare.py) 中的 `commission`，在新私有目录生成一份固定图对的 `BINDING.json`。私有路径和启动参数不写入模型请求。
2. 在独占 Blender 中打开登记的现稿完整副本，保留已存状态和活动的正脸相机。仅从自己的宿主取得本机端口。运行前单独比对读取器、绑定和解释器的可信摘要。
3. 可信调用方执行下例。输出目录必须是新目录，父目录已存在。读取器用一次隔离进程完成两个普通工具调用与一次私有复核，关闭自己的连接器，保留操作者的 Blender。

```python
import json
import subprocess

process = subprocess.run(
    [str(python_exe), "-IB", str(owner_dir / "reader.py"),
     "--binding-sha256", known_binding_sha,
     "--port", str(owner_port),
     "--current-file", str(active_copy),
     "--out", str(new_private_directory)],
    input=b'{"origin_xy_px":[985,610]}\n',
    capture_output=True, timeout=60, check=True,
)
pins = json.loads(process.stdout)
```

标准输出的 `observation`、`live` 和 `seal` 给出三个实际文件的凭据。保留这份直接收到的输出。若退出非零、输出缺失或摘要不一致，本次观察不可用。不得寻找同名旧文件替补。传入额外的路径、端口、选稿、阈值或权限会在连接前拒绝。

## 同会话连续选点

若多个位置属于同一张照片，可在可信 Python 进程中用 `RegisteredStripSession` 绑定一个 `LiveSpatialMCPServer`。服务构造和检查示例见 [读取器](reader.py)。以下是普通工具的两组实参。第二组中的占位值由调用方替换成第一组返回的原值。

```json
{"include_image":true,"query":{"mode":"reference_strip"}}
```

```json
{"include_image":false,"query":{"mode":"reference_strip","photo_ref":"<当前服务签发的原值>","origin_xy_px":[985,610.25]}}
```

- 第一组返回登记正脸原 PNG、图像摘要、坐标系和条带几何配置。图像左上为原点，向右和向下为正。连续值原样使用，无半像素补偿。
- 第二组返回当前锚点、分段状态、位移界、原因和从起点是否连续。已有充分证据时还返回 `evidence_ref` 和 `evidence_sha256`。全部未知时无可取的证据票。部分未知时只使用有明确证明的部分，不能越过空白接续。
- 在下一次选点或重领图之前，拥有该通道的 Python 宿主执行 `channel.handoff(evidence_ref, session_id=server.default_session_id, origin_xy_px=xy)`。如请求显式传入了自己的 `session_id`，复核时传入同一值。该调用重新向 Blender 核现场，返回 `observation`、`binding` 及相应摘要。只需要 v1 时可使用相同签名的 `channel.evidence`。普通工具不接收此私有凭据来执行任何写入。
- 完成后关闭通道和本方的连接器。使用 `run_stdio_mcp_server(service, registered_strip=channel)` 时，标准输入结束会关闭两者。普通 stdio 输出只是图与摘要，完整证据需要由拥有通道的进程取出。
- 同服务重复选点可沿用当前照片。重领照片、文档重开或现场失效后，必须按当前状态重新签发。旧票不能在其他进程、另一会话或另一坐标复用。该票不通用于其他原生点查或 M6 图库。

## 证据消费边界

从受信调用本次接收的路径、字节和摘要验证私有文件。对比 `SEAL.json` 的登记、配对、摄取、合同、方法和 `OBSERVATION.json`。在线方法指向 `BINDING.json`，安装的逐项来源见其 `installation`。核对 `LIVE.json` 的 `evidence_sha256` 等于观测文件摘要，`binding_sha256` 等于按下式得到的现场摘要。

```python
import hashlib
import json

def content_sha(value):
    blob = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")
    return hashlib.sha256(blob).hexdigest()
```

短票仅保存在签发它的服务实例内。两个进程交接时，先在签发进程调用 `handoff`，再把这次收到的内容和摘要交给接收端。相同会话名无法恢复短票。测试覆盖独立启动的 Windows 进程，未覆盖进程内存克隆。

接收端独立复核当前文档代际、网格和对象实例、源稿、当前帧、单位、绑定相机、显示、原有序数组及本次精确选点。相同路径、端口、原图或三角号不足以证明相同现场。SHA-256 能检测内容差异，不能单独说明谁签发了证据。受信启动、直接回包和现场复核都要保留。期间发生任何编辑后，旧观察不自动延伸到新状态。

`front_depth_min_mm` 和 `front_depth_max_mm` 以现稿视深减旧稿视深计，正号表示现稿较深。面号、顶点号、面角号均从零起，重心按各片的有序顶点解释。锚点表明现稿正面选中位置及其材料对应。四路完整可见性以区间的状态、每视角记录、连续性和逐片证据为准。所有写入、可否参考、许可范围、恢复策略和交付验证都由接收方独立处理。

## 工程复核

- [独立审核](audit_closed.py) 从关闭的传输文件还原内容。它用本次公开坐标和已验证安装清单为原独立评分器单列请求及方法头，再核实原裁片、位移界和四路首层。原始观测和封存文件不变。
- [长会话验证](stdio.py) 验证标准输入输出和连接关闭。[宿主接线](isolated_host.py) 只接受摘要匹配的只读查询。[批次驱动](harness.py) 在隔离副本内施加变化，不使用用户桌面。
- [跨进程反例](cross_process.py) 重放既有现场。另见 [可信入口参数反例](test_owner.py) 与 [可移植测试](../test_registered_strip_live.py)。
- [汇总器](summarize.py) 的四个位置参数依次是原批、S、T 和现场批的私有根目录。已有原件可直接只读复核，不能用报告替代缺失的私有输入。
