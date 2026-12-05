# 原图通路启动条件

080 的实际工程放行依据是普通 Blender、生产 stdio 和真实 App 在冷会话成功交付本案原图，且同线程及额度按合同复用并复算。模型收到这些图、收到同稿前后原图与最后选稿都是正式观察。另设一次只读收图探针，用来提前找模型侧故障。

探针首次启动在模型投递前遇到独立 Python 导入错误，恢复后仅投了一个实际模型回合。该模型给合法框查询多传了 `pictures:"none"`。实发在严格参数校验就被拒，模型收到错误、没有图像。第二次尝试在探针自己单次上限处停住。探针已消耗并保留，未换题重投。

普通 App 已实收 080 新入口生成的原始 PNG。另逐块复核这些图与 079 同一 App 和模型路径收到的原始图片完全相同。等价对照只能支撑内容包装与已有图像通路可用。080 有效模型收图仍须从本轮实际正式原件计，探针仍判失败。三格正式题、计数和停止规则按固定合同执行。[探针实际失败](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/consumer/visual_qualification_002/FAILURE_AUDIT.json) · [080 App 逐包对照](D:/HumanEye/runs/M6-PLUGIN-REFINE-CONCISE-REFERENCE-REVIEW-080/scoring/ACTUAL_APP_PREFLIGHT_INDEPENDENT.json)
