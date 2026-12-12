"""Render an offline contact sheet of the original, forecast and preregistered history."""
from hashlib import sha256
from html import escape
from pathlib import Path
import argparse
import json
from PIL import Image

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-DIRECTION-108")
OUT=ROOT/"intake"
PAGE=OUT/"Compare.html"
TITLES={"lee":"Lee · 原例","holdout":"Lee · 边缘例","unseen":"Lee · 本轮留验",
        "artec":"Artec · 原例","new":"Artec · 已有渐变","fresh":"Artec · 107 留验"}


def pin(p):
    with p.open("rb") as f:
        return dict(path=p.as_posix(),sha256=sha256(f.read()).hexdigest(),bytes=p.stat().st_size)


def read(p):
    return json.loads(p.read_bytes())


def panel(key,slot):
    def href(p):
        assert p.resolve(strict=True).is_relative_to(ROOT.resolve())
        return "../"+escape(p.relative_to(ROOT).as_posix())

    def value(name):
        return read(slot/(name+".json"))["value"]

    photos={e["role"]:e for e in value("GALLERY")["originals_delivery"]["files"]}
    received=value("FORECAST")
    box=received["selection"]["box"]
    data=received["surround_reference"]
    saved=False
    items=[]
    assert not (slot/"PREVIEW.json").exists()
    study=received["photo_direction_research"]
    assert not study["write_authority"] and not study["trial_consumed"]
    stamp=study["sampling"]["joint"]
    where=list((ROOT/"fixture").glob(f"D_{key}_*/DIAGNOSTIC.json"))
    assert len(where)==1
    qa=read(where[0])
    assert study["eligible"]==qa["eligible"]
    if study["eligible"]:
        shots=qa["isolated_readback"]["pictures"]
        roles=("front","oblique")
        sources=[shots[v]["photo"]["original"]["originals"]["on"] for v in roles]
        errors=[shots[v]["computed"]["worse_channels"] for v in roles]
        label="108 研究估计 · 未写入"
        info=f"原光下，正面和斜侧分别有 {errors[0]}、{errors[1]} 个像素通道离旧照更远。"
    else:
        new={e["role"]:e for e in data["originals_delivery"]["files"]}
        sources=[new["front_candidate"],new["oblique_candidate"]]
        label="107 原路径预测 · 对照"
        info="双视采样未通过。中列保留普通入口给出的 107 对照图。"
    cond=stamp["condition"]
    status=f"{cond:.3f}" if cond else "秩不足"
    text=[f'<article id="{key}"><h2>{TITLES[key]}</h2><p>两视合计 {stamp["rows"]} 行，{stamp["columns"]} 个纹素，联合条件数 {status}。{info}</p>']
    x=(box["x1"]+box["x2"])//2
    y=(box["y1"]+box["y2"])//2
    for role,after,title in zip(("front","oblique"),sources,("正面","斜侧")):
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
                            f'--x:{x};--y:{y}"></span>{caption} ↗</a>')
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
<title>局部偏色 · 两视原光对照</title><style>
body{{font:17px/1.65 system-ui,sans-serif;color:#e9eff0;background:#16191b;margin:auto;max-width:1380px;padding:36px 4%}}
h1,h2,h3,p{{margin:6px 0}}h1{{font-size:clamp(24px,4vw,38px)}}h2{{font-size:24px}}h3{{margin-top:1.2em;font-size:17px}}
p,footer{{color:#c5cccf}}a{{color:#a7ded5;text-decoration:none}}a:hover{{text-decoration:underline}}
article,footer{{border-top:1px solid #43555b;margin-top:30px;padding-top:22px}}
div{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}img,.zoom{{width:100%;display:block;margin-bottom:6px}}
.zoom{{aspect-ratio:1;background-repeat:no-repeat;background-size:654.5454545% auto;background-position:calc((var(--x) - 110) / 12.2 * 1%) calc((var(--y) - 110) / 12.2 * 1%)}}footer{{font-size:14px}}
@media(max-width:680px){{div{{grid-template-columns:1fr}}}}
label{{color:#ddd}}input{{width:180px;vertical-align:middle}}.zoom{{image-rendering:pixelated}}
</style><body><header><small>HUMAN EYE　/　108</small><h1>皮肤偏色 · 旧照与原光对照</h1>
<p>左列为当前图，中列为隔离重渲的估计或原路径对照，右列为登记旧照。点击可打开 1440 × 1440 原图。全部为只读研究，未试笔、未另存。</p>
<label>正面局部显示范围　<input id="widthpx" type="range" min="40" max="280" step="10" value="220"> <output>220</output> 像素</label>
<nav>{jumps}</nav></header>{"".join(panels)}<footer>Artec Group Inc. / Artec 3D · Face　｜　Infinite-Realities · Lee Perry-Smith　｜　CC BY 3.0<br>
本地工程对照，含受控偏色。请保留同目录的工程数据和原图。</footer><script>
document.querySelector('input').oninput=e=>{{
 const span=Number(e.target.value)
 document.querySelector('output').value=span
 for (const tile of document.querySelectorAll('.zoom')){{
  const pos=name=>100*(Number(tile.style.getPropertyValue(name))-span/2)/(1440-span)+'%'
  tile.style.backgroundSize=144000/span+'% auto'
  tile.style.backgroundPosition=pos('--x')+' '+pos('--y')
 }}
}}
</script></body></html>"""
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
