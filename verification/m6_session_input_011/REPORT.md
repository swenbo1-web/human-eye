# M6-SESSION-INPUT-011 · 会话首次读取

**修复后的 N/P 两格均在版本 0 完成首次读取，预飞 20/20，交付核验 12/12。** 合同基线为 `3887d37dff009208551d3a175ed6a3fd5abff782`。本批使用无答案的 100 顶点 Blender 夹具和两张实际斜视渲染，给每格绑定四个参考／当前图像角色。 [冻结合同](CONTRACT.md) [实际预飞收据](private/acceptance_004/private/PREFLIGHT.json) [交付核验](DELIVERY.json)

## 故障与修复

010 的正式准备入口由 `prepare_inputs.main` 调用 `source_bundle` 和 `create_cell`。旧 `create_cell` 写入 `consumer_cases/<格>/input.npz`，随后把规格和会话状态指向这一份文件。MCP 桥接器可以列出工具，首次公开读取则由 `Bridge.state()` 检查状态文件引用是否属于 `sessions/<格>`，旧布局因此收到公开的 `tool_execution_failed` 和私有的 `session_state_artifact_outside_cell`。010 合成预飞单独创建了会话内几何包，跳过了正式创建链路。

011 的版本化入口从固定 Git 对象取出原组件。创建阶段一次读取原包，写入消费者镜像和当格会话内副本，并让 `spec.initial_npz`、`state.initial_npz`、`state.current_npz` 同时指向会话副本。创建返回两个文件的身份。旧 `create_cell`、实际公共 MCP 桥接器和会话保存 API 的源字节均完成对照。运行目录位于 011 本机私有子目录，依赖仍从原工作树的 verification 目录读取。 [入口](runtime.py) [运行代码身份](private/acceptance_004/RUNTIME.json)

## 首次调用和归属检查

| 格 | 创建路径 | 第一条公共调用 | 实测结果 |
| --- | --- | --- | --- |
| x01 | 010 旧版 | `images` | 原归属检查拒绝，未发送图像 |
| x02 N | 011 正常入口 | `state` | 版本 0、空操作、无待处理，对应几何及四图首次读取成功 |
| x03 P | 011 正常入口 | `state` | 版本 0、空操作、无待处理，对应几何及四图首次读取成功 |
| x04 | 011 正常入口生成的独立负例 | `state` | 仅将负例的 current_npz 指向 x03 的同字节包后，原归属检查拒绝 |

x02/x03 由同一创建函数完成实际 Blender 重开和本机几何校验，再经真实 MCP stdio 查看状态、收取四块 PNG ImageContent、执行数值读取。全部四图的 PNG、完整 RGB 与相机数据均匹配源夹具。数值工具核对 V/V0、三角形、源 ID 与 F/I ID，并通过通用像素接口对四图逐字节比较。N/P 的已登记状态在读取前后逐字节一致。两个数值进程各自尝试只读打开另一格的同字节会话包，均被拒绝。N/P 共六个工具接口相同，仅 P 额外列出 suggestion。实际建议调用和模型会话均为 0。 [旧首读](private/acceptance_004/private/stdio/x01_bridge/tool_01/PRIVATE_ERROR.json) [N 证据](private/acceptance_004/private/stdio/x02_bridge/BRIDGE_RESULT.json) [P 证据](private/acceptance_004/private/stdio/x03_bridge/BRIDGE_RESULT.json) [跨格状态拒绝](private/acceptance_004/private/stdio/x04_bridge/tool_01/PRIVATE_ERROR.json)

## 正常入口

在原 M6 工作树根目录使用现有 Windows Python。bundle.json 的 saved、packet、scene、spec 四个字段是中性准备文件的相对路径。images 列出 reference_view1、reference_view2、current_view1、current_view2，对应相对 PNG 路径和从 Blender 取得的完整 camera。夹具描述可作格式样例。tag 和格号用于区分新建会话。重复格号会在已有会话之前停止写入。 [bundle 示例](private/acceptance_004/private/fixture/bundle.json)

```powershell
$py = 'verification/m6_shape_train_001/private/venv/Scripts/python.exe'
$entry = 'verification/m6_session_input_011/runtime.py'
& $py -I -B -X utf8 $entry init --tag trial_01
& $py -I -B -X utf8 $entry create --tag trial_01 --cell c01 --bundle path/to/bundle.json
```

创建完成后，用该运行目录内的 consumer_bridge.py，从相同 Python 以 stdio 启动。传入 --cell 指向运行目录的 private/consumer_cases/c01，--route N 或 P，--audit 指向同一运行目录 private 下的一个新目录。通过 preflight.py --tag 使用新标签可执行同一创建入口的完整无答案验收。 [验收脚本](preflight.py)

## 时间与历史封存

| 运行 | 外层墙钟秒 | Blender 启动 | 结果 |
| --- | ---: | ---: | --- |
| acceptance_001 | 1.242 | 0 | 预飞未创建 stdio 父目录，已修复 |
| acceptance_002 | 5.117 | 4 | 合成文件默认压缩，正式元数据审计拒绝。夹具改为显式不压缩 |
| acceptance_003 | 10.216 | 6 | 18 项通过。其后增加独立跨格状态负例 |
| acceptance_004 | 11.201 | 7 | 20 项全部通过 |

最终预飞脚本内墙钟 11.048 秒。七个 Blender 子进程合计 5.987 秒，采样树 CPU 3.703 秒、最高采样树 RSS 363,225,088 B。四次外层预飞合计 27.776 秒。内外计时有覆盖。新建会话步骤的 x01/x02/x03/x04 墙钟分别为 0.863、0.792、0.794、0.794 秒，含各自实际中性副本重开。预飞的 CPU 是本机观测。 [分阶段时钟与原始运行索引](DELIVERY.json)

开始和结束均重算 010 的 2,708 份封存文件、343,131,989 字节，Git 与固定基线无差异。保留 c01 未保存失败、八格全分母和 N 3/4、P 2/4。010 质量评分重跑、训练、新付费调用、正式部署均为 0。工作树内原件由 011 清单逐份绑定，异地检查需访问这些原件及其绝对路径。 [历史核验](private/history_after.json) [清单](MANIFEST.json)
