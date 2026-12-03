# 048 风持双眼下缘对照

**轻档明显减浅了橙框眼下的一条 7 毫米横截线，但仍比蓝框对照更凹。** 这条线上，轻档比修前少凹 **0.458 毫米**，中心仍比左眼下的对应位置多凹 **0.307 毫米**。按眼角标点的可辨误差复算，轻档剩余差异在实测位置变动中为 **0.182–0.608 毫米**。这个范围是有限扰动实测加数值误差，不能外推为整片皮肤的误差界。[双侧横截线](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/BILATERAL_SECTION_7MM.png) · [三稿测量原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/MEASUREMENT.json) · [完整位置扰动](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/DETAIL.json)

## 实测结果

下表以每侧各自的横线端点连线为零。正值是凹深，负值是高于连线。

| 三份实物 | 蓝框左眼下中心（mm） | 橙框中心（mm） | 橙框比蓝框多凹（mm） | 橙框中心比修前少凹（mm） |
|---|---:|---:|---:|---:|
| 修前 | −0.250 | 0.515 | 0.765 | 0 |
| 轻微档 | −0.250 | 0.309 | 0.559 | 0.206 |
| 轻档 | −0.250 | 0.057 | 0.307 | 0.458 |

橙框横截线最凹的一点在中心靠外眼角约 **0.57 毫米**，三稿深度为 **0.661、0.468、0.232 毫米**。向鼻侧约 **1.97 毫米**的原有隆起则从 **0.046** 增为 **0.141、0.256 毫米**。最急转折没有减弱。已有起伏重新分配，不能把中心减浅等同于整条截线变平顺，也无法从该条线断定出现了肉眼可见的新折痕。较短的 3.5 毫米横线在普通入口实测中心仍有 **0.426、0.329、0.210 毫米**凹深。两条纵线因经过未确认同层的表面保留未知。[截线分段](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/MEASUREMENT.json) · [普通入口原件](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/ordinary)

完整 **7×3 毫米**眼下皮肤小片中，**251/377（66.6%）**采样同时有双方可用表面及该行自身端点，低于固定的 **80%**。橙框有 91 点的首层不符合所登记的局部皮肤，另有可见点所在行的端点不足以定基准。主皮肤以外的睑缘、叠层等表面没有纳入插值。有效可比数据支持上述横截线，整片剩余凹陷及折痕范围仍未知。[逐点有效与未知掩码](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration)

## 来源和误差

从 021 修前文件和 041 两份实际保存件分别重开。先只用修前图标记双眼的内外眼角，镜像鼻侧到外眼角的对应。宽度变化只用于确定中心的相对位置，两侧截线保持相同毫米尺度。三个未参与配准的下睑标记残差最大 **2.208 像素（约 0.344 毫米）**。粗查蓝框面 16730 和橙框面 50570 都实际命中，后续没有直接把粗查点当对应点。配准将橙框的原登记点映射到蓝框约 **(236.524, 422.958)**，落在有连续证据的左侧皮肤。两侧分别为材质槽 0 和 4，以 47 张实际首层三角面的原生共边证明这一路眼下皮肤及脸颊连续。材质槽不同没有用来扩大可测区域或写权限。[事前登记](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/FROZEN.json) · [修前配准和留出点](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/BASELINE_BINDING.json) · [真实首层路径](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/native_layer_continuity/RESULT.json)

正面连续截线两侧分别为 18、26 个实际首层区间。三个状态、两侧、正面与各自斜侧的已登记点及区间中点，**312/312** 个独立 Blender 射线命中预期来源，最大位置差 **0.000774 毫米**。斜视是逐样点证据。重复测同一表面差为 0，内存副本的 +0.250 毫米方向和量纲控制读回 +0.250 毫米。三份稿使用同一配准。记录的 25 个中心位移及 256 组标点角组合是有限敏感性检验。蓝框提供同一张脸的局部曲率对照，观察到的左右差异可能同时包含自然不对称和修前凹陷。[原生射线复核](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/bilateral_native_rays/RESULT.json) · [位置扰动与数值控制](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/DETAIL.json)

## 普通入口、外观和原有保护

用 041 的固定普通插件走三个实际 Blender 宿主及生产 stdio。右眼 7 毫米截线三次读回与独立原生重开一致。左眼原生面 16730 三次均可被普通观察读到。原精修测量在修前拒绝对侧来源，两份稿各在此前置登记校验处拒绝。双侧结果来自同一批真文件的独立只读测量。11 次实际业务共 **34.214 秒**，包括三次独占 Blender 和 stdio 开闭。[实际普通入口](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/ordinary) · [独立右侧原生核验](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registered_profile/RESULT.json)

两档各 57 个旧位移点。12,882 个蓝框一侧顶点、483 个对侧眼周保护点、518 个下睑保护点和 28,182 个原登记过渡范围外顶点逐点保持。点位保持不等于邻面或阴影保持。同机位原材质与中性对照都可见眼缘的棱角及交界，当前图无法把这些线条和阴影单独归因于测得的皮肤凹陷。美术接受仍由用户判断。[逐点保护](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/native/PROTECTION.json) · [同尺度原材质](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/material_comparison.png) · [同尺度中性表面](D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/neutral_comparison.png)

原生三次重开合计 **5.803 秒**，双侧数值计算 **3.390 秒**，三稿图像流程 **15.572 秒**。首份粗查因后台脚本导入路径失败，首次普通预飞因私有根路径准备失败，均保留失败和恢复。没有试笔、另存、用户方向窗口、模型或部署。
