# 117 复算

## 公开数据

在仓库根目录使用 Python 3.11 或更新版本。第一项只需标准库，第二项用项目原有的开发依赖。

```powershell
$v = 'verification/m4_context_117'
python -IB "$v/verify_public.py"
python -IB verification/run_portable_tests.py
```

第一条核对三份公开文件摘要，用逐件带符号位移和实际峰值重算主站、任一站与相邻两站，并核对首轮、底形、未改、交集和输入总计。跨面需原三角，公开表只能重算该列的汇总与子集关系。它不能重新生成私有模型、图片、几何首交、独占进程或助手回答。原始选择、原图、原始收发、现场退出和完整材料依据保留于机主本地。公开文件不含用户模型、账户或主机目录。

## 交付与安装

运行源用 `db6d7f263c1745f8bcfe6002c1e760ecc9bfe830`，版本 `9.7.2+m4m6context117.r2`。包内的 `KIT.json` 预期 SHA-256 是 `145403d96b1d3709d3ff09663bad199aeb51a29491e3fd469d7d325493b614f2`。ZIP 和 wheel 等其余摘要在 [COMPAT.json](COMPAT.json) 的 installation 项。按[独占安装说明](../m4_m6_current_point_113/KIT.md)使用。观察证据、菜单选择、数值投影与实写资格分开。

使用已有受信宿主的调用顺序为

```python
from human_eye_plugin.prepared_review import prepare_review

target = dict(binding_pin=binding, region_xyxy_px=box, intent=user_task)
prepared = prepare_review(owner_session=owner_session, ask=ask, **target,
                          preview="full", max_pixels=640*640, max_bytes=2_000_000)
# 打开本次独占副本，重核本次登记及当前的第一层。
brief = prepared.review_brief(host_port=port, workspace=workspace, **target)
# 一次只取所需的一层。不要将图、原始收发或前一份结果拼回下一次请求。
topics = ("stations",) if want_line else ()
packet = prepared.model_input(*topics, max_bytes=8192)
```

这里的 binding、box、端口、目录及预算均由宿主控制。ask 只将本次问题的 messages 与非空 output_schema 送到已有模型通道，解析答案后调用 question.answer。后续任务只用本次 packet.messages 或 MCP 的 packet.content 加必要用户意图。宿主若已有 M6 摘要实例，可直接使用 `human_eye_plugin.review_input.model_report(brief, *topics)`。该入口没有预选来源。需要完整原值时继续使用原 M6 接口。多个详情在一次调用中取并集，避免重复追加。

## 原机复验

下列是拥有相应私有材料的维护者使用的路径约定，不能用新生成的材料代替原件。下例 `$root` 为本轮隔离根，`$old` 为 116 的归档根。package 为原 r1，release 为最终 r2。安装目录包含 build、kit、installed、PACKAGE.json、INSTALL_PIN.json、VERIFIED.json 和独立的 ZIP。构建使用原 112 的 build.py、113 的 package_owner.py 与 setup_owner.py、116 的 verify_package.py。主运行包不引入分词器。复算专用隔离依赖位于 tools/python，tiktoken 为 0.12.0。tools/encodings 存放 o200k_base 与 cl100k_base 缓存，原 SHA-256 分别为 `446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d` 和 `223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7`。使用 encode_ordinary，UTF-8 按无空白的 JSON 计算，图块另算。M6 公开样例的 Git 对象需在本地，见 compat.py 的 M6 常量。

```powershell
$key = '5737d76b9213898de2c44beccd6449a6df202773d9ccfab77c48d54e1b8ec7b6'
python -IB verification/m4_prepared_intent_116/verify_package.py "$root/release" db6d7f263c1745f8bcfe6002c1e760ecc9bfe830
python -IB "$v/measure.py" "$old" "$root/release" "$root/tools" "$root/SEALED_REPLAY.json"
python -IB "$v/scoring.py" "$root" $key
python -IB "$v/compat.py" "$root" "$root/release" $key
```

上述入口只复读已锁定结果，已有文件须逐值相同。compat 会向本地内存回调重放已收答案，不重新向模型发题。原机用 116 正式三臂和开发原件，117 有二次正式曝光和独立开发控制。原始协议摘要为 `cc9ad2f052b352f03d57f1ed4e4e658325e4b182325b74b650b71abac18b2c14`，排程摘要为 `8e1063a863c6b06a53c82935617012129f1b44978207128586f90309f6f95ced`。复算前不修改被引用的文件。

## 另做实验

使用新的私有根、独立 Blender 和明确授权的输入。方案和控制条件见 [PLAN.md](PLAN.md)。原始实验用 116 make_pairs.py 的 development 先验收，paired.py lock 在 study 存在前锁定 r1 安装和方法。用 make_pairs.py 的 study 生成新件后，以返回摘要运行 paired.py schedule，再用新排程摘要运行 paired.py run。两臂选位前不读取 EVALUATOR_ONLY、历史、计分或旧答。协调器只把单项 interaction/QUESTION.json 中的题目、可选结构及 PREVIEW.png 交给助手。收到答复后对临时文件使用原子改名发布为 ANSWER.json。结构化时为仅含 choice 的 JSON 对象，其余为 JSON 字符串。协调器独占 TURN 及本地宿主。展示副本在读回答复后释放，保留原图、字节摘要、位置和答复。待 LOCKED.json 签发后才做 scoring。随机输入、次序和独立文件身份会变化，新一批要另列分母。
