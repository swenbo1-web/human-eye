# 104 普通工程

基线 A 固定在 `44c9035ea0961526dd1de1f2012d684bcf97afce`，候选 B 固定在 `709826eadde712f6d6e927b5d9ac8aee2675c096`。同一隔离 Blender GUI、七工具的原生产 stdio、110 秒请求和 105 秒宿主期限。真实 App 与自然题另列。

[工程逐格索引](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/ORDINARY_104.json) SHA-256 `4219c9d1fcad44fa02484203910bae20f550a735e3b5729e569219dbe273e47f`。索引从 production/TX.jsonl、RX.jsonl 逐次复核，关联 ARMED.json、RESULT.json、原生读回和本格交件。每格目录是 engineering/编号/texture，前景和共享格末级改为 foreground、shared。14 个运行实例已回收，均无残留监听或强制结束。71 次业务请求和应答共 22,957 与 334,426,646 字节。下列时间含启动和退出，若干独立运行有重叠，未据此比较快慢。WINDOW_MEMORY 记录每 100 ms 采样的窗口工作集，FORECAST_MEMORY 另以进程创建时间核过父子关系。采样不覆盖宿主就绪前，不能保证捕获瞬时峰值。

## 工程实物

Lee　[正面原图](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/da257605552dcfc819f3bccf47bd074a12bf2af4c6b9f22470ee6f3524b4889b/front.png) · [斜侧原图](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/da257605552dcfc819f3bccf47bd074a12bf2af4c6b9f22470ee6f3524b4889b/oblique.png) · [试后正面](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/48c65798d99228e3e795c795095875a0a366f29dcc745c30a3897cc6e588ee54/front-preview.png) · [试后斜侧](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/open_local_refine_colour_images/48c65798d99228e3e795c795095875a0a366f29dcc745c30a3897cc6e588ee54/target-angle-preview.png) · [可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_lee_001/texture/delivery/lift-colour-42138e2d56acf95d54f1685b.blend)

Artec　[正面原图](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/117e7f8aab0691940053314b4eb912fb9e2096d2c61822564bcbcb7831853e86/front.png) · [斜侧原图](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/117e7f8aab0691940053314b4eb912fb9e2096d2c61822564bcbcb7831853e86/oblique.png) · [试后正面](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/9e283375eea58dc5ca82dc2d8f6482ec815b86edcfdfb59ead8fc62a1079dbde/front-preview.png) · [试后斜侧](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/open_local_refine_colour_images/9e283375eea58dc5ca82dc2d8f6482ec815b86edcfdfb59ead8fc62a1079dbde/target-angle-preview.png) · [可编辑稿](/D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/b_save_001/texture/delivery/lift-colour-864cbd2a773b842c92e44ebf.blend)

按固定 Linear 正面框，Artec [930,500,1080,660)、Lee [965,570,1065,645)。两者各有 197 个待恢复纹素。每稿均先中性读取、再显式选择材质保护和画面改善，审核后另存，回读与重复同操作均未二次写盘。预测两张候选 PNG 与实际看稿两张试后 PNG 逐字节相同。原光下 Artec 正斜两视 256/275 个像素变化，Lee 3,472/3,829 个像素变化，全部向参照改善。正面框外分别变化 25、421 个像素。两视均无剩余差异。每稿两视共十条采样的贡献纹素、权重和两来源 RGB 另由 audit104.py 复算。完整作用域及冷开后的零反弹、直接底色、开关核验见独立 QA。

| 实机编号 | 业务 | 秒 | 观察 |
|---|---:|---:|---|
| a_001 / a_lee_001 | 各 1 | 12.175 / 5.016 | 两者初次取图库即报 local_refine_colour_sampler_footprint_unverified，原生状态不变 |
| b_save_001 | 8 | 148.023 | Artec 实改 197。484 面与纹素组合，968 次首层取样 |
| b_lee_001 | 8 | 68.373 | Lee 实改 197。430 面与纹素组合，860 次首层取样 |
| b_reduced_001 | 8 | 144.533 | 仅排除 73246 后实改 191，保留其六个作用域共享纹素 |
| b_foreground_001 | 8 | 146.374 | 窄前景遮新增影响区，保留 (2300,1392)，其余 196 均修复 |
| b_shared_001 | 8 | 149.617 | 独立使用同材质的物件保持原状，主体实改 197 |
| b_revert_001 | 7 | 190.745 | 审核后外改本稿采样，保存拒绝。复原采样后显式撤回至试前 |
| b_stale_001 | 5 | 97.814 | 选框后外改插值，原试笔及复查均拒，恢复后额度仍有 |
| b_strict_001 | 6 | 93.798 | 原票过期，重复比较复用原图，严格条件在试笔前拒绝 |
| b_bad_native_001 / b_bad_ref_001 | 1 / 2 | 14.500 / 19.182 | 一端改为旧 Closest 存证，分别在图库与选框拒绝 |
| b_closest_001 / b_closest_lee_001 | 2 / 6 | 75.639 / 71.235 | 沿用 103 各自旧框，提议 194 / 195、保留 3 / 2，清单与两视预测逐项等于 103。Lee 实试并精确撤回 |

缩权保留坐标按原图左上原点为 (2305,1394)、(2302,1393)、(2303,1393)、(2300,1392)、(2301,1392)、(2299,1391)。前景和缩权稿均允许少改，前景稿两视分别仍差 3 和 6 像素，缩权稿仍差 24 和 25 像素。Strict 格有实际保存权限。旧票拒绝、外改后的拒绝与撤回均有实际场景或稿件指纹，未将操作员在私有副本的改动计为插件写入。

## 复算方式

从本目录执行 `python -B audit104.py --output D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104/engineering/RECHECK_001.json`，输出须使用该目录中未占用的文件名。原审计首次直接调 103 路径守卫时按 103 根目录拒绝 104 的图片位置，改为本批根目录后用原证据重新审计。未更改产品、原件或重投实机格。

复现实机时，stage104.py 提供独立 Closest 输入，Linear 用本批 source/PUBLIC.json 和 source/CONTROLS.json。baseline104.py 需要未占用编号及 artec 或 lee。ordinary104.py 需要未占用编号、动作、`--branch`、`--commit`，Closest 另加 `--closest`。各格实参见索引 scope 与 candidate。普通实机每格只运行一次，撤回及负控用单独现场。
