# 071 周围皮肤能支持多宽的目标曲面

实际冻结的 Face 盲位没有从规则 A 的几何提名得到可估形范围。第一项具备两视原生面证据的提名为 12266，独立健康网格确认材料点变动恰为 0.000 毫米。其 84 个名义内圈点中，0 个通过睑缘留白和同层范围，0 个周圈点能参与拟合，三路均保持原形。[原生候选及保护](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/blind_geometry/PRE_SCORE.json) · [独立盲位评分](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/private_blind_score/SCORE.json)

## 独立指定位置的科学对照

在盲定位之外，使用制作样本时已封存的位置作为研究操作员给定部位。需要从当前真正损伤的表面重取光线和三角面，得到原生面 19854。中央健康网格在两项几何对照封存后才打开评分。制造样本来自 Sumner／Popović Face 的真实扫描。当前盲位选在旧 Face 开发位置的另一侧脸颊，改变 67 个原生点和相连的 173 张三角面。独立重开确认三角面、角索引、变换、材质和原始自定义法线编码保持，实际用于显示的方向可随形变改变。[样本独立重开](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/fixture_002/SOURCE_AND_FRAME.json) · [已封存的估形规则](D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_coarse_eye_cause_071/shape/FROZEN_METHOD.json) · [实际部位登记](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_registration/NATIVE.json)

所有候选共用 4.75 毫米内圈和单点 0.65 毫米上限。99 个内圈原生点通过固定同材质组件、各相邻面的中心和角内采样、正面及至少一个斜面的首层核验。67 个实损点全部在这 99 点中。周圈 5.5–8.5 毫米有 169 个采样点，各角向区段 16–26 个，独立复算 0/169 被施加过损伤。研究对照只用于比较，局部采样还留有亚采样规模遮挡的不确定性。对侧未经配准，没有用于估形。[逐点首层证据](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_geometry/native/FIRST_LAYERS.json) · [盲拟合和内部对照](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_geometry/PRE_SCORE.json)

| 同一范围、同一损伤 | 中央剩余内凹 mm | 160 张未标实损面深度 RMS mm | 未标超 0.15 mm 内凹面积 mm² | 未标受损面法线 RMS |
| --- | ---: | ---: | ---: | ---: |
| 保持当前 | 1.1092 | 0.31255 | 22.8778 | 13.91° |
| 一次局部邻点平均 | 0.8588 | 0.26518 | 22.3665 | 11.72° |
| 只由核实周圈拟合 | 1.1092 | 0.31255 | 22.8778 | 13.91° |

周圈估计在中心相对于当前皮肤给出 0.201–2.739 毫米的经验目标范围，留一角区绝对误差第 90 百分位为 1.152 毫米。两个值都超出事前 0.8 毫米范围宽度和 0.45 毫米误差门，候选保持原形。原健康中心实距 1.109 毫米虽落在区间内，未标实损点上直接采用拟合目标仍有 0.351 毫米 RMS 和 0.312 毫米平均向外偏差。另给与实测周圈完全相同、边缘值及一阶导数连续的两片内形，中心理论上仍相差 0.700 毫米，实网格允许点采样的最大差为 0.691 毫米。由这组周圈可报曲面范围和未知，未达到可提一笔的几何资格。[模型封存记录](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_geometry/PRE_SCORE.json) · [独立真值对照](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/private_operator_score/SCORE.json)

局部平均为对照，有 26 个损伤点改善超过 0.003 毫米，0 个明显变差。8 个原本健康点也发生亚阈值位移，最大 0.000204 毫米。硬保护和范围外逐点坐标改动均为 0。78 条接边的跨边斜率跳变 RMS 为 0.162→0.130，单边最大二面角增加 0.235°。数值候选仅以冻结的数组保存。没有提交到编辑器、写入交付稿或主张未验证的遮挡及审美通过。[独立接边和误伤评分](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/private_operator_score/SCORE.json)

## 复现及成本

首次制造读取时参考相机纵深超出了短射线范围，Blender 退出，没有输出损伤副本。第二次只改射线沿同一方向的起点，保留冻结像素、形状和半径。独立建样及磁盘重开分别为 1.67、1.94 秒。正式盲位取证加计算 5.00 秒，独立评分 2.97 秒。指定位置登记 2.01 秒，取证加计算 4.52 秒，独立评分 4.29 秒。五个正式 Blender 子进程均正常退出并清除专用配置，无新增模型调用。[第一次失败](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/fixture_001/private_score/build/BLENDER.log) · [固定证据清单](D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/ARTIFACTS.json)

`fixture071.py` 在新原件目录制造并独立重开，`run_experiment071.py` 接受已封存的 A 输出、Face 现场场景索引和事前独立的定位记录。它先固定两份当前数据的数值结果，再分别打开健康源评分。复现现有原件时使用不同证据目录，保留首轮和失败。私有健康数组、角色源文件和派生几何不进入 Git。
