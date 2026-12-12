"""Offline index of unmodified delivery files. No new images and no external resources."""
from hashlib import sha256
from pathlib import Path
from html import escape
import json
from PIL import Image

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
OUT = ROOT/"intake"
SLOT = ROOT/"engineering/b_artec_002/texture"
PAGE = OUT/"Artec.html"


def read(label):
    return json.loads((SLOT/(label+".json")).read_bytes())["value"]


def pin(path):
    with path.open("rb") as file:
        return dict(path=path.as_posix(), sha256=sha256(file.read()).hexdigest(), bytes=path.stat().st_size)


def link(path):
    assert path.resolve(strict=True).is_relative_to((SLOT/"delivery").resolve())
    return "../"+path.relative_to(ROOT).as_posix()


def render():
    receipt = read("VERIFY")
    assert receipt["verified"] and receipt["saved_file_unchanged"]
    links = receipt["user_delivery"]["links"]
    saved = Path(links["editable_blend"])
    assert pin(saved)["sha256"] == receipt["saved_file"]["sha256"]
    photos = {e["role"]:e for e in read("GALLERY")["originals_delivery"]["files"]}
    new = {e["role"]:e for e in read("DRAFT_ORIGINALS")["originals_delivery"]["files"]}
    work = [pin(saved)]
    blocks = []
    for view, label, after in (("front", "正面", "front_preview"), ("oblique", "斜侧", "target_angle_preview")):
        files = (photos[view], new[after], photos["history_"+view])
        assert links["registered_"+view] == files[0]["path"] and links["repaired_"+view] == files[1]["path"]
        row = []
        for record, caption in zip(files, ("修前原图", "实际试稿", "同机位旧照"), strict=True):
            path = Path(record["path"])
            item = pin(path)
            assert item["sha256"] == record["sha256"]
            with Image.open(path) as img:
                assert img.size == (1440, 1440)
                img.verify()
            work.append(item)
            href = escape(link(path))
            row.append(f'<a href="{href}" target="_blank"><img src="{href}" alt="{label}{caption}"><span>{caption} ↗</span></a>')
        blocks.append(f'<section><h2>{label}</h2><div>{"".join(row)}</div></section>')
    text = f"""<!doctype html>
<html lang="zh-Hans"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Artec · 底色试稿与同机位旧照</title>
<style>
body{{font:17px/1.65 system-ui,sans-serif;background:#121518;color:#e9ecf2;margin:0 auto;padding:32px 4%;max-width:1550px}}
h1,h2,p{{margin:.3em 0}}h1{{font-size:clamp(24px,3vw,40px)}}h2{{font-size:20px;margin-top:26px}}
a{{color:#b7ded6;text-decoration:none}}img{{width:100%;display:block;margin-bottom:8px;border-radius:4px}}
a:hover img{{outline:2px solid #b7ded6}}span{{font-size:15px}}section div{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}
footer{{border-top:1px solid #47515e;margin-top:32px;padding-top:16px;color:#afb8c3;font-size:14px}}
@media(max-width:720px){{section div{{grid-template-columns:1fr}}}}
</style><body><header><small>HUMAN EYE　/　105　/　ARTEC FACE</small>
<h1>局部偏色 · 工程试稿</h1>
<p>本稿估计调整了 107 个底色纹素。请点开原图查看细节，正面选区在距左边 930 至 1080、距上边 500 至 660 像素处。</p>
<p><a href="{link(saved)}">可编辑 Blender 副本 ↗</a>　材质节点 Human Eye - Local Colour 的 Fac 为 0 时显示修前，1 时显示试稿。</p>
</header>{"".join(blocks)}
<footer>全幅 PNG 均为 1440 × 1440。旧照用于估计颜色，试稿仍有残差。原光下，正面框外有 14 个成图像素变化。<br>
Face · Artec Group inc. / Artec 3D · CC BY 3.0　|　本地工程对照，请与同目录的工程文件夹一起保留。</footer></body></html>"""
    OUT.mkdir(exist_ok=True)
    with PAGE.open("x", encoding="utf-8") as f:
        f.write(text)
    with (OUT/"OPENABLE.json").open("x", encoding="utf-8") as f:
        json.dump({"page":pin(PAGE), "cases":[{"case":"Artec", "retained":work}]},f,indent=2)
    print(pin(PAGE))


if __name__ == "__main__":
    render()
