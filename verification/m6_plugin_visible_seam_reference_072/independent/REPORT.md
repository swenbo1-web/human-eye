# 072 · 独立 Face 的着色过渡实稿

Sumner/Popović Face 的独立受控样本可以用原普通精修工具修复一处明确的局部着色异常。试稿改动 18 个明确许可的面角，未移动任何几何点和原有形态键。普通另存成功，新 Blender 实际重开、关闭和恢复本笔均通过。新的画面提名在这份已验证的着色损伤上没有给出候选。实际试稿按已指出部位由工具处理，属受控着色个案。

## 冻结来源和可见范围

源是 018 留下的真实 Face 健康扫描，SHA-256 `a301d80919911365f85a7784bd1282f22af091af7ac253457e9c7ecdd5f9968a`，与风持足球角色的制作来源独立。沿用 071 的相机与双眼眼角，在画面右眼下原生可见的同一层建立一个新位置。先固定粗区内的种子搜索、四种控制、评分范围和噪声界。在原始三角拓扑上仅改变一组可见角方向，强度最大 32°。稳定的原生中央三角是 `16605`，正脸约 `(1093.174, 689.659)`。全体损伤为 13 张原生三角、5.608764 mm²，实际正斜首层均能见到这 13 张。正脸共有 802 个像素首先命中损伤三角，全在画面右粗区。画面左真损伤为 0。斜侧实际有 721 像素。几何、材质、UV 及其他原生数组不变。[冻结规则](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/fixture_001/private/FROZEN.json) · [两视原生及真值投影](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/truth_001/MASKS.json)

排名收到的只有当前稿、批准的粗眼区、固定双视、同态重读、只旁路当前自定义法线的常规 Blender 对照，以及同一受损几何和法线下一次改灯渲染。健康源和真正动过的角一直留在独立评分侧，两个排名都先冻结才揭晓真实位置。另有原本健康且同一网格、同法线，只有 `Lamp 01` 能量由 9.300 变为 5.580 W 的独立控制。[公开原始图和灯光对照](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/fixture_001/public/IMAGE_SOURCES.json) · [健康同网格只换灯](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/negative_001/IMAGE_SOURCES.json)

两份健康状态复用现场的合法同层角方向登记走原普通入口评估，均保持原稿且不给试笔。当灯光变暗时，两视实际 RGB 最大变化均有 52/255，原生角方向仍与同一公开求解参考相合（最大差 0.00000452°）。这两个整槽各为 13.92 秒与 10.21 秒。[健康原生回执](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/controls_001/face_healthy/RESULT.json) · [同网格换灯原生回执](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/controls_001/face_light_only/RESULT.json)

同一粗区和预算下，原 071 首选是同处的 `16606`，覆盖 10/13 张真损伤面，4.339153/5.608764 mm²。正面命中 614/802 像素，剩余 188 个漏掉；斜侧命中 556/721，剩余 165 个漏掉。另两处是健康皮肤上的复看线索，没有进入编辑。072 的图像冻结结果没有候选，因此漏掉画面右侧全体已见损伤。本例说明独立角色还不能采用该画面规则做默认发现。[071 同预算预测](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/image/face_001/legacy/COMMON_BUDGET_PREDICTIONS.json) · [072 先冻结的预测](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/image/face_001/PREDICTIONS.json) · [同分母复算](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/INDEPENDENT_AUDIT.json)

## 真实试稿和保护

在明确指定这处现物后，仍从当前受损网格推导目标。以脱开自定义法线的同一网格作为局部光滑方向，再用距中心 3.5–7.5 mm 的当前同层周圈校验，四个扇区的有效面角为 228、216、252、252，留一扇区方向 P90 约 0.00000336°，低于冻结的 5° 门。试稿使用一个全量的许可着色方向操作。光环和损伤面两视均为材质槽 0 的首层。原生读取量得中心比两端弦线向外 0.2130 mm，本笔不改这个几何读数。曲面不需要由该色带推断或重建。授权范围仅为中央三个顶点对应的 18 行角方向，保护含下睑、对侧和邻近原生皮肤，完整网格的圈外范围由原普通入口逐行核对。求解未使用隐藏健康网格。[受损当前稿推导出的参考](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/permission_001/CURRENT_RING_GUIDE.json) · [普通现场回执](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/RESULT.json)

| 实际测量 | 修前 | 试稿 |
|---|---:|---:|
| 中心角方向对健康样本的差 | 25.6019° | 0° |
| 许可内最大角方向差 | 31.9996° | 0° |
| 未标整区超过 0.1° 的真损伤面面积 | 5.608764 mm² | 0 mm² |
| 正脸真损伤像素超过 2/255 RGB 通道差 | 768/802 | 0/802 |
| 斜侧真损伤像素超过 2/255 RGB 通道差 | 691/721 | 0/721 |

两视均没有一个真损伤像素变差超过 2/255。距真损伤投影两像素防抖边界以外，实际修前和试稿最大变化为零。真实重开核对 173,490 个区外面角的编码和求值方向逐位相等，原位置、拓扑、边朝向、UV、材质索引保持。几何状态无变化，所以没有新增几何遮挡、接触或翻面。每个修改顶点各面角之间的方向反差仍为零，与正常对照一致。普通保存回执通过独立重开，另开的 Blender 实测关闭记住了修前原始数组，恢复逐位回到已选稿。关闭／开启实渲和普通工具实际收到的前后图逐像素相同，两视最大色差均为零。[原生保存文件](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/delivery/lift-native-face-072-controlled-stroke.blend) · [独立重开与开关](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/reopen_001/READBACK.json)

## 原图及时间

原图均可在进程回收后打开。[双眼正脸修前](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/front_before.png) · [双眼正脸试稿](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/front_preview.png) · [斜侧修前](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/target_angle_before.png) · [斜侧试稿](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/target_angle_preview.png) · [局部修前](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/closeup_before.png) · [局部试稿](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent/selected/closeup_preview.png)

准备夹具含固定渲染 4.68 秒，独立两视真值投影 1.94 秒，健康同网格换灯 3.06 秒，当前邻域拟合 1.33 秒。原 `007a98965a03066050cb35331814bde14c5037ee` 的真实普通 GUI、stdio、实际试稿和核验完整槽 43.031 秒。工具分段为评估 1.95 秒、试稿 7.45 秒、大片图和局部图 4.76 与 4.24 秒，终审 1.27 秒、保存 1.12 秒、独立保存核验 5.05 秒。八图经普通协议传输约 17.19 MB，关闭回收 0.98 秒。额外的独立 Blender 读回与开关渲染 4.74 秒。该工程槽没有模型输入或推理。试稿仍需人工判断真实角色观感，结果只覆盖此已知着色损伤。[普通逐步回执](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/ordinary/physical_001/face_independent) · [额外独立 Blender 进程](D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent/REOPEN_001_PROCESS.json)
