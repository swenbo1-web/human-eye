# 108 独立制备与来源隔离

本目录仅用于制备端。原件位于 `D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108`。规划依据 `98a39a78453cfa8063adbba55e9253c9abcdd4e7`，实施起点 `c4ce663e15f621b1dbb8477d7f9dfcf7ff2a3619`。原受测五例按开发档案单列。

## 位置先于估计

先从原许可的同机位档案核可用的同层区域。要求与早先同源色变区域隔开两格正常邻圈。原框内满足该条件且具有两视密度与完整授权的皮肤仅剩窄带和零星点。新样本按新域实际中心投影平移一次与原框同尺寸的框。既有框均保持。新框、生成规则和定位理由在 `vault/RULE.json` 与 `vault/BASIS.json`，未改实际权限、原几何、镜头或材质。色向与幅度由预置哈希规则生成，与拟合、渲染及评分相互独立。制备不测估计器、不调整位置追求效果。

`vault/FREEZE.json` 的 SHA-256 为 `d6a79dedc6bdfc1146738354efad6048b7f570f5f8d6b67ed7a23bb9f114cf6b`。它锁定规则、真实制作脚本及依赖、材料点、首次双视验证和独立评分输入。原始资格 `vault/qualify_001/RAYS.json` 逐点记录两视首层、实际命中位置及原生面。两视均要求同源可见，中心投影不重叠，采样密度按三角面内每纹素的实际两视投影面积复核。`vault/DOMAIN.json` 对每格在各原生面上的裁切片积分，并核 Linear 扩展后涉及的全部使用面仍在许可内。完整可见性、可辨系数和写入资格仍由普通入口及独立证据判定。首次资格一次通过，私有 Blender 进程用时 2.302 秒，退出码 0。

## 隔离和重放

私有 `vault/NEW_SCORE.json` 的键为 `current`、`clean` 和 `indices`，含固定摘要。最后一项引用只有 int32 左上行列 `yx` 数据的 NPZ。只在未知位置的输出另行锁定后提供给独立评分。运行环境仅允许本次当前场景及同源净化旧照、原生登记和原相机。制备脚本不进入算法、普通插件或研究渲染。程序对比与独立评分由各自进程处理，不能从资格通过推断估计成功。

实际命令沿 105、106 固定辅助函数，使用 NumPy、Pillow 及 Blender 5.2。先在隔离新目录按同一规则运行 `python -B source108.py freeze`。待开发输出与产品锁定、取得指定摘要并留存 `vault/AUTHORIZED.json` 后，执行 `python -B source108.py publish new_001`，只读复验用 `python -B source108.py verify new_001`。已发件不重复制作。运行镜头仅生成当稿双视，两张历史照片保持既有净化原字节，当前图片只去掉含路径的 File 块。PNG 字节与 RGB 分开核对。审计日志只覆盖 Python 可见打开，原生操作另核实际开档、唯一打包图、外部引用与进程回执。原作署名与同源证明沿旧档保留，Artec Group inc. / Artec 3D 的 Face 和 Infinite-Realities 的 Lee Perry-Smith 依 CC BY 3.0 使用。
