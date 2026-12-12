# 107 普通 Blender 与生产入口的核收

[本机工程件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/) 按会话分目录。每个实际会话独立启动普通 GUI 和生产 stdio，登记本次独立复制的输入，不给产品、渲染或普通会话接入评分图。脚本内所有点位、步长和保护结论均取自普通回包及实物，固定框从登记输入取得。

## 核收顺序

1. [replay107.py](replay107.py) 读 106 封存的 A，按真实版本、归档清单、原始收发、关闭记录及保留的全帧 PNG 复算。旧清理已经去除临时重复图，直接重放旧完整核验脚本会在该类文件处停止。这里从保留的两次原始渲染和对应登记照片复算全图 RGB，不重建旧目录。四例 14 次原服务请求与另外 19 槽的 57 次分开列在 [A_REPLAY.json](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/A_REPLAY.json)，不计入 107 实跑。旧控制含另进程完整贴图、缺失和错配来源、缺恢复意图、健康、单视、换光、双视矛盾等。
2. [ordinary107.py](ordinary107.py) 沿用 105、106 的普通宿主和既有试笔、四图、审核、保留和撤回。一个进程只取得一个公开来源。工程参数依次为本轮唯一目录、资料、动作，另传 `--commit` 与 `--product`。A 为 `99a6eac3de58e32eda8897adfa9a5ee0b6ef3341`，B 为 `377e361f6f53bdee4d2bacd7945c8c2c16d6537c`。四个已知例按 `new`、`artec`、`lee`、`holdout` 顺序独立运行。两份 Artec 分别是 106 已公开的旧渐变和原开发例。107 的新位置用 `fresh`，须另传已签发的 `--fresh-sha256`，A 和 B 使用相同输入。动作 `save` 表示原光资格满足才继续提案，按明确选项试笔、看稿、另存并核回。工程操作人作出的保留或撤回仅用于研究。
3. [audit107.py](audit107.py) 独立解码两视原图，按每通道的误差是否增加计数，另核拍摄机位、会话、登记、原生状态和提议构成的摘要。保留种子、验证区与实际提议三种数量。与 A 比较时，先查整步原图逐视摘要和全部提议路径。每个实际试稿还须核收到的四张图同预测候选字节一致。相对健康底图、横纵边、无反弹以及冷开的独立复核另行登记。

`ARMED.json`、`INDEPENDENT_INPUTS.json` 与 `GUI_OPEN.jsonl` 记录来源。每格均有 `production/TX.jsonl`、`production/RX.jsonl` 及各阶段原包。时钟为真实 RPC 及主机采样，累计时长包含其他工作并行期间。渲染、客户端、GUI 和端口各自保留退出记录。复现要先保留原目录，使用单独环境和新输出名。

## 同源独立撤回

[真实收件及撤回](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_revert_001/texture/RESULT.json) 取自旧渐变的另一个当前副本。工具先预测，然后把前次已获准材料决定的原票直接用于独立会话。拒绝后只读检测当前稿。第二次同条件评估复用原光读数并签发新票。尝试本会话已失效的原票后，原生检测再次核实没有改动。后续明确使用复测的新票，核试稿四图与审核，审后将试稿纹理插值切换，提交应拒绝。恢复外改后实际执行撤回，核对笔前和笔后状态相同，最后检查本次笔数已使用。

清理前的核收不接受路径缺失。清理后如需复查，可用 `audit107.py --allow-cleaned-duplicates --output <新文件>`，仅限原交付目录内 SHA-256 和字节数均相同的临时 PNG 副本。真实全幅渲染和公开链接均要求原路径仍可读。首次启动前的驱动连读曾因来源检查临时借用配置未复位，读取下一项时缺少 `texture`。已限于单次来源检查并在退出时恢复，六套输入在发起业务前逐套通过。

## 真实存件

| 受控工程副本 | 正面、斜面有变化的原光像素 | 正面框外变化 | 同源交付 |
|---|---|---|---|
| 106 渐变 B | 186、187 | 13 | [文件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/delivery/lift-colour-901cf62f9f7ccb45750b6769.blend) · [五个原始链接](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_new_001/texture/RESULT.json) |
| 原 Artec B | 232、250 | 21 | [文件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_artec_001/texture/delivery/lift-colour-685ff715c17d93a6e8c000b7.blend) · [五个原始链接](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_artec_001/texture/RESULT.json) |
| 新留验 A | 214、231 | 26 | [文件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/a_fresh_001/texture/delivery/lift-colour-e38521e1556122f8de5acf4f.blend) · [五个原始链接](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/a_fresh_001/texture/RESULT.json) |
| 新留验 B | 214、231 | 26 | [文件](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_fresh_001/texture/delivery/lift-colour-42a3460894d6ef38e65f96e6.blend) · [五个原始链接](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_fresh_001/texture/RESULT.json) |

旧渐变保留绿色，严格保护仍因正面框外 13 个原光像素变化拒绝写入。两份 Lee 的复测仍有通道恶化，均停在试笔前。[原 Lee](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_lee_001/texture/FORECAST.json) 的正面红色 3 个、斜面红色 10 个和蓝色 1 个，[另一份 Lee](/D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-RESPONSE-107/engineering/b_holdout_001/texture/FORECAST.json) 的斜面蓝色 1 个。新留验两臂首轮均已满足工程原光条件，实际四图逐字节相同，保留单通道的策略在新位置没有触发。
