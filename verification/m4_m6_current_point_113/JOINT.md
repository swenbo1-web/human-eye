# 113 · 单包接线与独立复核

[观察方法与对照](README.md) · [M6 的登记要求](../m6_plugin_current_point_113/README.md) · [受信宿主示例](joint.py) · [回归](test_joint.py) · [原始回包核对](verify_joint.py)

## 可用入口

在可信环境中完成当前源登记并启动 M6 专用只读服务。M4 调用器、M6 接收器、生产 stdio 均须导入同一个安装目录。两个模块按各自的进程和票据工作，共用同一独占 Blender、同一工作副本和同一端口。保留 Blender 打开直至读数结束。具体约定如下。

1. 宿主校验发行包，在私有目录执行 [登记器](prepare.py) 的 `commission`。保存它返回的 `BINDING.json` 完整路径、长度、SHA-256 三元组。请从受信登记环境获取三元组，禁止请求方提供摘要、路径、端口或可执行入口。
2. 给 M6 配置相同的当前来源、相机、材质和半开框，并用 M6 当前专用会话。工作副本必须是独占的字节副本，拒绝原件和原件的硬链接。使用绝对路径，`out` 的父目录归本次宿主私有且已存在，末级目录必须是新的。
3. 在宿主内用下例连读。模型只提供 `region_xyxy_px`。其余名称表示可信宿主自己的变量。在运行前加载组合安装，确保 `human_eye_plugin` 从受信的安装位置导入，核验应用代码完整性。回调同步返回 `tools/call` 的完整 `result`，保留原 PNG 图块。不要把错误转为空结果。

```python
from verification.m4_m6_current_point_113.joint import review_current

def call_tool(name, args):
    result = m6_client.request("tools/call", {"name": name, "arguments": args})
    return result["result"]  # m6_client here returns a JSON-RPC envelope

answer = review_current(
    binding_pin=registered_owner_pin,
    python_executable=trusted_python,
    current_file=private_working_copy,
    host_port=blender_port,
    session_id=m6_session,
    out=new_receipt_directory,
    region_xyxy_px=approved_box,
    call_tool=call_tool,
    include_profile=True,
)
```

宿主自动运行一次 `reader.py`，只把框送入标准输入。读取该调用的标准输出三份文件凭据，核对方法、登记、两条真实请求、选择区域、端口、源文件、文档、网格实例和证据摘要。原标准输出保存在私有 `OWNER_STDOUT.json`。M6 自取图票并重算双视可见性，跨文档时停止传点。只查主点用 M6 两笔；显式查五站用十笔。M4 没有主点时下发零笔，M6 复查未通过时不给替补。遇到宿主异常应中止本次调用。保留拒绝记录，禁用旧数据回退。

`confirmed_current_point` 说明本次当前点可复查，历史和修复方向仍为未知。四个邻站须各自重新实测。重复调用需新目录和新证据。私有凭据文件只供本地核对，公开接口不可提供接收原始文件或任意回调的功能。

## R1 实测

单包产品 `28a89025adb99c9af5a91717b250d3429c224579` 基于 M6 `f8dfb11d466e0c2a41f96b013b9600c9e3abc0c9` 定向移入 M4 观察通道。接线示例的实测提交为 `7d19d6c45a28ba25e7432e762f12cd0dcd51346d`。运行源 257 件在 Git、wheel 和安装间逐字节一致。版本 `9.7.2+m4m6current113.r1`，wheel SHA-256 `8fe47c73540445a604984dc6702883881ac16735f427aa1323c0e399c3325763`。两个分支的历史分叉很早，本次只验证定向移植的兼容性。

| 同一开发件的运行条件 | M4 读 | M6 当前读 | 独立历史读 | 五站复核 | 全窗秒 |
|---|---:|---:|---:|---|---:|
| 独立安装，M6 113 | 2 | 10 | 6 | 通过 | 11.553 |
| 112 加相同的 M6 增量 | 2 | 10 | 6 | 通过 | 10.499 |
| 同一安装，分进程 | 2 | 10 | 6 | 通过 | 10.881 |
| 同一安装，使用上面的接线示例 | 2 | 10 | 0 | 通过 | 8.056 |

四次主点及五站复量数据逐字段相同，文档摘要按现场变化。最后一行 `review_current` 自身耗时 3.763 秒。各行工作量不同，耗时仅作诊断。四次来自同一开发件，不能相加作为四个独立模型。K 对照在先前的隔离实现上完成，组合验证未重开。

另有 29 笔 M6 现场对照，拒绝 14 笔，包含 3 笔专用会话旁路。相同进程和路径重开文件后，M6 独立取图核对时发现文档已变，旧点请求 0 笔。M4 重取后重新复量成功。相机偏移、顶点变化、前挡、再次重开均产生拒绝并在恢复后重新领取。M4 侧专用 stdio 同样保留 21 项预期拒绝。所有观察只读，未赋予编辑权限，正式环境未切换。

## 开发验证

在仓库根运行下列命令。使用 Python 3.11 以上、NumPy 和 Pillow。构建脚本、只读示例与回归放在源码仓库的 `verification` 下，wheel 仅含产品运行源。

```powershell
python -B -m unittest verification.test_current_surface_focus verification.test_reference_strip verification.test_registered_strip_live
python -B -m unittest discover -s verification/m6_plugin_current_point_113 -p "test_*.py"
python -B -m unittest verification.m4_m6_current_point_113.test_joint
```

依次为 56 项 M4、26 项 M6 和 11 项宿主示例控制。宿主单元测试用合成收据，现场结果单列。仅持有私有原始记录的审计员可以运行 `verify_joint.py <M4 根> <M6 根> <本地已核摘要表>`。该脚本只读归档并核对所选真实调用，无法据此生成新现场凭据。源文件、登记图、会话令牌、接收目录和原始线包不随公开分支发布。
