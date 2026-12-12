"""Index exactly the ordinary files. No re-encoded images and no output for a refused repair."""
from hashlib import sha256
from html import escape
from pathlib import Path
import argparse
import json
from PIL import Image

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-COHERENT-PHOTO-COLOUR-106")
OUT=ROOT/"intake"
PAGE=OUT/"Compare.html"
TITLES={"artec":"Artec · 原例","lee":"Lee · 原例","holdout":"Lee · 上轮留验","new":"Artec · 新留验"}


def pin(p):
    with p.open("rb") as f:
        return dict(path=p.as_posix(),sha256=sha256(f.read()).hexdigest(),bytes=p.stat().st_size)


def read(p):
    return json.loads(p.read_bytes())


def panel(key,slot):
    base=slot/"delivery"
    def href(p):
        assert p.resolve(strict=True).is_relative_to(base.resolve())
        return "../"+escape(p.relative_to(ROOT).as_posix())

    def value(name):
        return read(slot/(name+".json"))["value"]

    photos={e["role"]:e for e in value("GALLERY")["originals_delivery"]["files"]}
    received=value("FORECAST")
    box=received["selection"]["box"]
    data=received["surround_reference"]
    measured=data["views"]
    saved=(slot/"VERIFY.json").is_file()
    count=received["footprint"]["proposed_texels"]
    items=[]
    if saved:
        verification=value("VERIFY")
        assert verification["verified"] and verification["saved_file_unchanged"]
        links=verification["user_delivery"]["links"]
        p=Path(links["editable_blend"])
        items.append(pin(p))
        assert items[0]["sha256"]==verification["saved_file"]["sha256"]
        new={e["role"]:e for e in value("DRAFT_ORIGINALS")["originals_delivery"]["files"]}
        sources=[new["front_preview"],new["target_angle_preview"]]
        info=(f'已调整 {count} 个纹素。原光正面框外有 {measured["front"]["regions"]["outside_box"]["changed_pixels"]} 个成图像素变化。'
              f'　<a href="{href(p)}">打开可编辑副本 ↗</a>')
    else:
        assert not received.get("assessment_ref") and not (slot/"PREVIEW.json").exists()
        new={e["role"]:e for e in data["originals_delivery"]["files"]}
        sources=[new["front_candidate"],new["oblique_candidate"]]
        errors=[len(v["regressions_xy"]) for v in (measured["front"],measured["oblique"])]
        info=(f'只读预测涉及 {count} 个纹素。正面 {errors[0]} 处、斜侧 {errors[1]} 处像素有通道偏差增大，已停在落笔前。')
    label="实际试稿" if saved else "预测图 · 已拒绝"
    text=[f'<article id="{key}"><h2>{TITLES[key]}</h2><p>{info}</p>']
    x=(box["x1"]+box["x2"])//2
    y=(box["y1"]+box["y2"])//2
    for role,after,title in zip(("front","oblique"),sources,("正面","斜侧")):
        if saved:
            assert photos[role]["path"]==links["registered_"+role] and after["path"]==links["repaired_"+role]
        row=[]
        for rec,caption in zip((photos[role],after,photos["history_"+role]),("修前原图",label,"登记旧照")):
            p=Path(rec["path"])
            checked=pin(p)
            assert checked["sha256"]==rec["sha256"]
            with Image.open(p) as image:
                assert image.size==(1440,1440)
                image.verify()
            items.append(checked)
            row.append((href(p),caption))
        if role=="front":
            text.append('<h3>正面局部 · 同一选框附近</h3><div>')
            for url,caption in row:
                text.append(f'<a target="_blank" href="{url}"><span class="zoom" style="background-image:url({url});'
                            f'background-position:{(x-110)/12.2:.6f}% {(y-110)/12.2:.6f}%"></span>{caption} ↗</a>')
            text.append('</div>')
        text.append('<h3>'+title+' · 全幅</h3><div>')
        for url,caption in row:
            text.append(f'<a target="_blank" href="{url}"><img loading="lazy" src="{url}" alt="{title}{caption}">{caption} ↗</a>')
        text.append("</div>")
    text.append('</article>')
    return "\n".join(text),dict(case=key,retained=items,actual_edit=saved)


def gallery(create):
    entries={k:v for n in ("B_LOCK","TEST_LOCK") for k,v in read(ROOT/(n+".json"))["outputs"].items()}
    panels,receipts=zip(*(panel(k,Path(entries[k]["forecast"]["path"]).parent) for k in TITLES))
    jumps="　　 ".join(f'<a href="#{k}">{v}</a>' for k,v in TITLES.items())
    body=f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>局部偏色 · 四例原光对照</title><style>
body{{font:17px/1.65 system-ui,sans-serif;color:#e9eff0;background:#16191b;margin:auto;max-width:1380px;padding:36px 4%}}
h1,h2,h3,p{{margin:6px 0}}h1{{font-size:clamp(24px,4vw,38px)}}h2{{font-size:24px}}h3{{margin-top:1.2em;font-size:17px}}
p,footer{{color:#c5cccf}}a{{color:#a7ded5;text-decoration:none}}a:hover{{text-decoration:underline}}
article,footer{{border-top:1px solid #43555b;margin-top:30px;padding-top:22px}}
div{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}img,.zoom{{width:100%;display:block;margin-bottom:6px}}
.zoom{{aspect-ratio:1;background-repeat:no-repeat;background-size:654.5454545% auto}}footer{{font-size:14px}}
@media(max-width:680px){{div{{grid-template-columns:1fr}}}}
</style><body><header><small>HUMAN EYE　/　106</small><h1>皮肤偏色 · 旧照与原光对照</h1>
<p>左列是本次修前，中列是实际试稿或被拒的预测，右列是登记旧照。点图打开 1440 × 1440 原件。只有 Artec 原例通过落笔前的两视检查并另存，效果仍有残差。</p>
<nav>{jumps}</nav></header>{"".join(panels)}<footer>Artec Group Inc. / Artec 3D · Face　｜　Infinite-Realities · Lee Perry-Smith　｜　CC BY 3.0<br>
本地工程对照，含受控偏色。请保留同目录的工程数据和原图。</footer></body></html>"""
    ledger=OUT/"OPENABLE.json"
    if create:
        OUT.mkdir(exist_ok=True)
        with PAGE.open("x",encoding="utf8",newline="\n") as file:
            file.write(body)
        with ledger.open("x",encoding="utf8") as f:
            json.dump(dict(page=pin(PAGE),cases=receipts),f,indent=2)
    assert PAGE.read_bytes()==body.encode()
    assert read(ledger)==dict(page=pin(PAGE),cases=list(receipts))
    print(pin(PAGE),sum(len(a["retained"]) for a in receipts))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--create",action="store_true")
    gallery(cli.parse_args().create)
