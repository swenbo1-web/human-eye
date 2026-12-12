# 106 普通 Blender 与生产 stdio 验证

工程件在 [本机独立目录](/D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106/engineering/)，历史 105 的三例只读同一封存原件。[A_REPLAY.json](/D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106/engineering/A_REPLAY.json) 记录 A 正常请求和回包、两次渲染、四处旧偏差、来源和关闭。第一次离线写清单时缺新目录，创建后重读同一批文件，未启动历史宿主。

每个 106 工程槽单独开 GUI、单独起生产 stdio、复制该例的登记资料，使用净化后的原光图。输入和脚本打开记录分见每格 `ARMED.json`、`INDEPENDENT_INPUTS.json`、`GUI_OPEN.jsonl`，原始收发在 `production/TX.jsonl` 与 `production/RX.jsonl`。每次普通操作有同名 JSON 和进程内存采样。调用时钟以普通生产进程收到回包为准，各格 `wall_ns` 包括宿主和服务收尾。各格并行部分不应累计为真实等候。内存为 GUI、生产进程及子进程的采样峰值。读文件记录限于 Python 打开事件，原生渲染另对照输入和进程回执。

## 读回

[A 原件校验程序](replay106.py) 使用 105 的 47467a3e5。106 初版 6cd2c4b4c1293e74f7162202eea458ee6da88a3d 使用 `product_B`，三例均因原光通道恶化在试前停住。减半版 99a6eac3de58e32eda8897adfa9a5ee0b6ef3341 使用 `product_B2`，其余机制相同。三开发的初版和减半版分别为 `b_{artec,lee,holdout}_001` 与 `_002`，其中 holdout 为 105 已知样本。106 唯一新留验为 `b_new_001/texture`。每个请求的 `FORECAST.json` 记录原生实测，实际提供采样证据时按下列口径核实。

- `tested_envelope` 是候选外围检测总数。保留字段 `estimated_changes` 的这个数字不代表可修数量。整个 Linear 影响区通过的数量见 `eligible_envelope`，从已查种子走到的提议见 `proposed`，其中种子本身为零步。
- `audit106.py` 逐项检查相邻来源、步长、同连通块、旧 A 信号摘要。若有减半，先按渲染进程定位首轮原图，逐通道核回两套真测，逐项核实提议集合及向零取整。三开发另同每例初版原包交叉核实。未通过原光检查只保留候选读数。实际可编辑交件以 `delivery` 的冷开回执为准。
- 只有用户明确选择材质保护才提交试笔请求。严格保护、旧票及外部改动另开受控副本。撤回副本在审后改变当前采样，确认普通提交拒绝，恢复并实测撤回。`qa_independent_preview/ACTIVE.blend` 仅供独立核验撤回前试稿。
- 健康、换灯、单视、方向矛盾、错来源、缺来源、缺恢复意图和错相机均为独立控制；同源历史完整贴图的回归在 `engineering/full_reference` 使用独立宿主和登记，不进入照片路径。

## 复现

在本次提交的独立工作树使用 Python 3、NumPy、Pillow 及同版 Blender。调用 [ordinary106.py](ordinary106.py) 的参数顺序为唯一新目录名、案例、动作，另传 `--commit` 和 `--product`。例如 `repro_001 artec save --commit 99a6eac3de58e32eda8897adfa9a5ee0b6ef3341 --product product_B2`。重演使用全新空白目录，禁止覆盖封存件。完整底图另加 `--variant complete`。无档案例使用 [missing106.py](missing106.py) 并传唯一目录名和完整提交号。独立运行 [audit106.py](audit106.py) 时使用 `--output` 指定同一工程根一个尚不存在的 JSON。原生保存、独立评分和清理分别登记，未触发的步骤不套用别例分数。
