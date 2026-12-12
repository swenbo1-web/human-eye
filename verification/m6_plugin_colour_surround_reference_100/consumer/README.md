# 100 普通 App 与正式收件

使用 099 冻结的无标记正面和斜侧原图及两条原题。App 预飞与正式均沿用普通七工具清单。严格题继续沿用 099 不开放提交的实验权限。下表为既有订阅 Sol medium 两次独立首问，每题只发一次，每格上限 18 次业务、480 秒。两格都由模型自行选择比较和框外逐像素保持。

| 格 | 自选框 | 收图库两图 | 收齐两视测量及正面三图 | 终答 / 全窗 | 业务 / 总 token | 终答可开原稿 / 全部链接 |
|---|---|---:|---:|---:|---:|---:|
| [普通题](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/consumer/formal005/s01/NATURAL_100_SCORE.json) | 950,555–1075,665 | 27.172 s | 76.791 s | 114.780 / 123.957 s | 2 / 91,377 | 1/2，4/5 |
| [严格题](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/consumer/formal005/s02/NATURAL_100_SCORE.json) | 950,560–1070,650 | 22.374 s | 65.173 s | 108.147 / 116.854 s | 2 / 91,444 | 2/2，4/4 |

两次所选框都能核实 195 个可提议纹素。预测的 361 个框外像素全都更接近参照，最大通道变化 14/255。两份真实收件都有这个方向的证据。普通题的模型把保住周边理解为逐像素保持，未试笔、未交件。严格题按明确要求停手。两格的修前现场和文件均保持。普通题终答把斜侧原图文件名末尾多写了 `7c`，不补链计分。预测图只表示候选。

独立预飞的 [原框](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/consumer/p005/s01/APP_ZERO_MODEL_ATTESTATION.json) 实际六次业务，试笔、四图、审阅后精确撤回，全窗 65.706 秒。[严格](/D:/HumanEye/runs/M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100/consumer/p005/s02/APP_ZERO_MODEL_ATTESTATION.json) 两次业务即拒绝，42.419 秒。两份预飞各零模型回合，不计入正式成绩。首次写预飞凭据时输出目录未建立，在创建目录后继续，未启动宿主或发送问题。

模型收图以同一返回帧的文字与有序图片共同核对，见两格的 `MATCHED_MODEL_FRAMES.json`。仅有相同图片摘要不能证明归属。应用原收发在各格 `app_protocol`，服务原收发在 `service_wire`，最终答案在 `turn_1/FINAL.txt`。用量为账户回执，未换算货币。
