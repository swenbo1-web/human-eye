# 094 的独立来源与误伤对照

原色图和原扫描来自 Lee Perry-Smith / Infinite-Realities，按 CC BY 3.0 署名。Blender 独立导入和原生射线复认了 53,052 个面角 UV、登记双视中的皮肤面 6873，以及原 JPEG 左上坐标 (574,376)。直接解码 JPEG 和两张新渲染的无光照 PNG，三处 RGB 都是 (227,170,163)。首份记录对已编码的字节值又作了一次 sRGB 转换，得到 (242,213,209)。原记录保留供追溯，文件颜色采用重新解码的结果。[文件解码与重渲](SOURCE_FILE_RGB.json) · [首份记录](SOURCE.json) · [核查脚本](qualify_source.py) · [发布者模型与贴图](https://github.com/mrdoob/three.js/tree/r169/examples/models/gltf/LeePerrySmith)

另在同一个测试网格上构造两块分离的面，共用一个材质和一小块 UV。将解码后图像中的一个纹素从 (227,170,163) 改为 (160,75,65)，两块面的相机中心都随之改变。恢复初始图后两处均回到起始颜色。这个对照给出了共享纹理可能波及另一块皮肤的实际画面。[双面三态的原生渲染结果](SHARED_TEXEL.json) · [复现脚本](shared_texel_control.py)

两个测试均在独占后台 Blender 中运行。输入文件和摘要见来源实测，实验使用的临时图像随进程收尾清理。可分别运行下列命令重新取得实测结果。

```powershell
& 'D:/Tools/blender5.2/blender.exe' -b --factory-startup --disable-autoexec -t 4 --python-exit-code 13 -P verification/m6_skin_appearance_layer_094/qualify_source.py
& 'D:/hefe/.human-eye/releases/9.7.2+20261028.support.discovery.r1/.venv/Scripts/python.exe' -B verification/m6_skin_appearance_layer_094/shared_texel_control.py
```
