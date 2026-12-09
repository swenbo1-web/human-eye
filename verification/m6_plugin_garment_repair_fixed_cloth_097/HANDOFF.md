# M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097

**工程未过正常姿态保护，候选不移交。** 真实普通 Blender 做出了可撤回袖片稿。独立进程复验 584 个姿态，49.5 帧的七对和其余已测横穿全部清零。两个原本有间隙的姿态却被推开 0.013949 和 0.012426 毫米。隔离活稿已用普通工具精确撤回，修形模型题未投。[实际普通试稿和撤回](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097/engineering/b_physical_001/midpose/RESULT.json) · [独立冷开反例](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097/fixture/oracle_b_physical_003/COLD_READBACK.json)

固定围边能可靠支持本例许可点的移动，独立弯折对照也被正确拒绝。真实袖片的 69 个子帧结点冷开完整重现。问题出在最后一个确证横穿和首个确证分离之间，插值在已经分离的两个实测时刻仍有正值。渐变时的峰速与原动作相同，离散峰值加速度仍升高。同峰值平台的峰速约 21.72 m/s，渐变约 1.43 m/s。[弯折对照](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097/engineering/b_anchor_001/anchor_bend/PREVIEW.json) · [平台和渐变的独立实测](/D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097/fixture/profile_context_001/INDEPENDENT_ONLY.json)

普通近接回归 2/2，两个样本姿态和图像身份保持。没有新增模型任务。修形新证据停留在原位反例和工程试稿，未形成用户交件。[完整报告](REPORT.md) · [原始证据索引](EVIDENCE.json)
