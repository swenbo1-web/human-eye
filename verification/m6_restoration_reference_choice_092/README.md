# 092 规划预检 · 把参照和光照分开试

选定 Lee Perry-Smith 作为 091 之外的第二个角色。独立 Blender 逐份打开已经封存的凹陷稿、同姿态原形稿、同形换灯稿；没有执行试笔，也没有读取 075 的私有评分。三份都是 9,279 个原生顶点、17,684 张三角面，面序、姿态和材质分配相同。凹陷稿的坐标与原形不同。

**换灯是可以实证的反例。** 原形与换灯稿的全部求值坐标、逐角法线、材质显示色均相同。两份文件采用 Blender Workbench 的不同摄影棚照明，分别是 `Default` 和 `basic.sl`。两份正脸原图共 1,884,143 个像素的 RGB 不同，最大差 76/255，取景矩阵相同。这给了实施一个明确检验：插件会不会在皮肤几何完全未变时把阴影当成凹陷。

**第二个角色的数据也有局限。** 眼下公开的 285 个有效采样位置只落在 68 张不同的原生面上；横线、纵线、平行线依次覆盖 13、10、10 张面。原登记有 231 个保护采样位置。这里使用本人外眼角跨度 U 和既有复量界。原登记为只读，实际普通试笔还需要验证受限范围，不能据这份预检下笔。将原形作为明确提供的同侧档案只在本轮受控实验成立；它与损伤副本来自同一原扫描。

风持的两种比较独立保留。同稿双眼过去实测有 251/377 个位置可比，另一项跨版本试验在 81 个位置中找不到可证的同一块皮肤。前者可以描述不对称，后者无法给出还原方向。Artec 保留 091 的真实可编辑稿、524 面原评分和可见侧分项，作为已有能力的回归。

[实验方案](../../docs/M6_PLUGIN_RESTORATION_REFERENCE_CHOICE_092_TASK.md) · [逐文件与原生复核](CASEBOOK.json) · [Lee 原形正脸](/D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/release_001/lee_perry_smith/healthy/front.png) · [同形换灯正脸](/D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/fixture/runner_input/release_001/lee_perry_smith/different_light/front.png)

在有 Blender、NumPy 与 Pillow 的项目本机执行 `python -B qualify_092.py --verify`，会重新打开三个场景、解码九张 PNG 并核对封存摘要，不写输入。此处只确认试验材料与原有证据，新增的普通产品结果由实施和独立验收分别记录。
