# 070 · 保存后的着色层可以继续编辑

两份普通插件半量保存件均在独立 Blender 添加原生表情形态键、顶点组和普通位移修改器，另存成第二份可编辑稿。第二份文件在禁用自动脚本、未安装本批面板的干净 Blender 中仍然显示选中的着色，表情与位移也继续生效。着色方向直接存在现有网格的授权角上，文件无需 Geometry Nodes 复制皮肤或者驱动表情。许可角原值与修改值同存。用户安装面板后可关闭或恢复本笔，再保存该选项。

| 真实保存件 | 原生表情单开 | 普通位移单开 | 两项都开 | 启停着色后的区外编码／方向差异 |
| --- | ---: | ---: | ---: | ---: |
| 风持，原生点 20334 | 1.00000098 mm | 0.99999832 mm | 1.99910370 mm | 0／0（109,671 角） |
| Yunhex，原生点 3784 | 1.00000016 mm | 1.00000016 mm | 2.00000033 mm | 0／0（111,400 角） |

表情与位移单开时各只有那个顶点移动。组合位移只确认两个原生动作均通过。着色关、开、再开的全部求值点、拓扑、UV、面材质、硬边、旧形态键、新键和权重在相同几何状态下逐项一致。对照由另外的 Blender 进程从未着色原件独立添加同两项编辑，并改一个远离授权区的原生着色角。第二存稿关闭着色后和该对照的完整签名一致，外部着色再编辑也一直保留。实际同形状下风持 17 个、Yunhex 12 个许可角切换成功。角度保护针对同形状、同编辑条件，变形引起的实际求值法线变化仍由 Blender 正常产生。[风持二存实物和逐项原件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/RESULT.json) · [Yunhex 二存实物和逐项原件](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/RESULT.json)

## 使用可撤回的用户入口

在 Blender 5.2 的 **编辑 → 偏好设置 → 插件** 菜单选择从磁盘安装下方的 ZIP，启用 **Human Eye Local Shading**。打开任一原有普通半量文件或后续编辑研究稿，在物体模式选中对应皮肤。绿色三角的 **网格数据属性 → Human Eye Local Shading** 面板有 **Disable Local Shading／Enable Local Shading** 按钮。关闭只恢复这一批角值。新保存的状态就是下次打开时看到的状态。本批的隔离插件与正式桌面分开。

[面板安装 ZIP](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/user_addon_001/human_eye_local_shading_control.zip) · [ZIP 与受测产品的字节对应](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/user_addon_001/ADDON.json) · [风持二存研究稿](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/author/continued_edit.blend) · [Yunhex 二存研究稿](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/author/continued_edit.blend)

两份二存研究稿分别在有真实窗口、隔离 Blender 配置和 DATA 属性页的独立进程验收面板注册和按钮对应的原生操作。验收调用了与按钮相同的操作，未使用用户鼠标。界面控制依赖安装 ZIP；默认 Blender 读写已存的原生着色和网格。069 旧件可按原 Geometry Nodes 开关查看，其阻挡以后编辑的反例继续保留。新面板认 070 逐行记录。[风持真实 GUI 记录](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/gui/GUI_RESULT.json) · [Yunhex 真实 GUI 记录](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/gui/GUI_RESULT.json)

同角已经修改、给另一对象共享网格以及真实新增一个顶点三类冲突分别在两个真实第二存稿的独立副本触发。撤回被拒，现有角值、共享对象和新增拓扑保持。明确处于原许可之外的远处角改动则与撤回本笔相容。最早的私有风持预飞曾在测试脚本手工还原硬边后过度要求 Blender 求值立即逐位恢复，该核验失败留存。另一份同批预飞在刻意混合拓扑破坏的 Blender 进程访问异常。后续把合法新编辑、实际写盘和破坏性控制分开，两资产的六个实际冲突均在写入前停止。[风持冲突](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001/conflicts/CONFLICTS_RESULT.json) · [Yunhex 冲突](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001/conflicts/CONFLICTS_RESULT.json) · [首轮风持失败](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_pilot_001/author/BLENDER.log) · [首轮 Yunhex Blender 异常](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_normal_only_pilot_001/author/BLENDER.log)

| 独立实际阶段，全窗 | 风持 | Yunhex |
| --- | ---: | ---: |
| 无着色原件添加同样表情和位移 | 3.019 s | 2.191 s |
| 从普通保存件添加新编辑并实际二存 | 7.794 s | 5.725 s |
| 无插件干净重开和读取 | 3.101 s | 1.488 s |
| 装插件的独立重开和切换 | 6.799 s | 5.911 s |
| 实际 Blender GUI 入口和切换 | 6.531 s | 7.249 s |
| 第二存稿的隔离冲突控制 | 4.635 s | 4.283 s |

各阶段均包括各自的 Blender 启动、实际检查和退出。记录确认全部私有配置目录清理，绑定输入保留原摘要。这个过程没有模型、正式设置或资产部署。[风持阶段收据](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/wind_ordinary_001) · [Yunhex 阶段收据](D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070/native/yunhex_ordinary_001)
