# 021-R1 复现

固定任务是规划提交 `3696dcf63606c71ec86a8714de9b61580b00a259` 下 `docs/M6_PLUGIN_LOCAL_REFINE_ENTRY_021_REVIEW.md` 的 021-R1 一节。实施仅复用风持 V21 同一工作副本、原生面登记及 021 工程候选。

在原实施工作树运行以下命令复核原件和重建产品。展开目录应是新建空目录。原始主线归档、受测源码和实证数据保存在本机。

```powershell
$v = Resolve-Path 'verification/m6_plugin_local_refine_entry_021_r1'
$parent = Resolve-Path 'verification/m6_plugin_local_refine_entry_021/PRODUCT.patch'
$previous = 'D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021'
$raw = 'D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1'
$out = 'D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1-rebuilt'
New-Item -ItemType Directory $out
tar -xf "$previous/candidate/base.tar" -C $out
Push-Location $out
git -c core.autocrlf=false -c core.whitespace=cr-at-eol apply --whitespace=nowarn $parent
git -c core.autocrlf=false -c core.whitespace=cr-at-eol apply --whitespace=nowarn "$v/PRODUCT_R1.patch"
Pop-Location
python -B "$v/seal_r1.py"
```

实际起点是主线 `a566bb5b3b023cc4cea5188fc498f74fb6e04258` 加 021 补丁。按字节核对的源码清单在 `candidate/PATCH_REPRODUCTION.json`。本批通过常规 `human_eye_plugin.production_server` 和原版 BlenderMCP add-on 的私有回环端口运行，正常写入和所有反馈都从同一工具过。真实客户端收发存于 `runtime` 的各代 `ordinary` 与 `ordinary_reconnect`。原始记录通过 `HANDOFF.json` 定位。

`run_r1.py <新代名称>` 重走主工程。参数 `--case fail` 和 `--case unknown` 各自设置 021 已封存的近邻几何控制，再通过正常入口核对拒绝。实际配置的 `visual` 使用随原件封存的 `fixture/VISUAL.json`，`reopen` 绑定标准 Blender 可执行文件及摘要。两项能力均须置于经过隔离的可编辑连接配置中。

普通工具目录列出 `view_preview` 和 `verify_delivery`。有一份当前草稿后，传其 `preview_ref` 和同一 `session_id`，默认返回同机位修前及当前的正面、斜侧各一张。用 `view_set=portrait` 读取全脸。保存返回写盘身份，随后用 `operation_id` 查询独立核验。用真实新 Blender 读回文件、对象、具名层权重和实际生效网格。失败与未能核实有各自的回包。

`independent_r1.py` 从本轮未经候选预读的原生修前、真实轻档临时副本与选稿分别独立渲染。它以 `--wire` 读取实际客户端 RX，以 `--native-images` 读取该代 `delivery/.local_refine_views`。另须给 `--before`、`--light`、`--delivery` 和新的 `--out`。使用已有带 Pillow 与 NumPy 的本机解释器运行即可。三处文件身份及实际完整命令在最终交接记录中。
