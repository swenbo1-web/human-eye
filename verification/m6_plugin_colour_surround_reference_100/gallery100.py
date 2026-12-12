"""Read-only local index of original photographs. No image transcoding or aliases."""
from pathlib import Path
import json

from intake100 import ROOT, pin, read


def file(row):
    path = Path(row["path"])
    assert pin(path)["sha256"] == row["sha256"]
    return path.relative_to(ROOT).as_posix()


def case(title, description, assessment, actual=None):
    comparison = assessment["surround_reference"]
    assert comparison["status"] == "measured"
    images = {item["role"]: file(item) for item in comparison["originals_delivery"]["files"]}
    if actual:
        for item in actual["originals_delivery"]["files"]:
            key = item["role"].replace("target_angle", "oblique").replace("before", "source").replace("preview", "candidate")
            assert pin(ROOT/images[key])["sha256"] == item["sha256"]
            images[key] = file(item)
    views = {}
    for view in ("front", "oblique"):
        measurement = comparison["views"][view]["regions"]
        region = "outside_box" if view == "front" else "whole"
        views[view] = measurement[region]
    return {"name":title, "note":description, "box":comparison["selected_photo_box"], "actual":bool(actual),
            "images":images, "views":views, "count":comparison["material"]["proposed_texels"]}


def formal(slot):
    directory = ROOT / "consumer/formal005" / slot
    assert read(directory / "RESULT.json")["count_actual_turns"] == 1
    bodies = []
    for table in (directory / "service_wire").glob("*/OUT.jsonl"):
        for reply in map(json.loads, table.open("rb")):
            blocks = reply.get("result", {}).get("content", [])
            if blocks and blocks[0]["type"] == "text":
                message = json.loads(blocks[0]["text"])
                if message.get("surround_reference", {}).get("status") == "measured":
                    bodies.append(message)
    assert bodies
    title = "普通任务" if slot == "s01" else "严格任务"
    return case(title, "本次模型选框的只读比较。此处按插件原始回包打开文件，终答文字中的链接单独计分。", bodies[0])


def ordinary(sub, title, note):
    path = ROOT / "engineering" / sub
    return case(title, note, read(path / "FORECAST.json")["value"], read(path / "DRAFT_ORIGINALS.json")["value"])


PAGE = """<!doctype html><html lang=zh-CN><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>第 100 轮 · 同光照原图对照</title>
<style>
*{box-sizing:border-box}body{background:#162126;color:#e7eeec;font:16px/1.6 system-ui,sans-serif;margin:auto;max-width:1240px;padding:18px}
h1{font-size:23px;margin:0 0 10px}p{margin:8px 0}small,#note{color:#c0c8c7}
a{color:#a6ebe1}button,select{font:inherit;background:#25363d;color:#fff;border:1px solid #75888b;border-radius:6px;padding:6px 12px;cursor:pointer;margin:4px 6px 4px 0}
button[aria-pressed=true]{background:#a6ebe1;color:#102125}img{display:block;width:min(100%,73vh);height:auto;margin:auto}#stage{background:#101719}
#stats{font-variant-numeric:tabular-nums}#controls{display:flex;align-items:center;flex-wrap:wrap}
</style>
<h1>皮肤底色 · 同机位原图</h1>
<div id=controls><select id=task aria-label="选择记录"></select><select id=angle aria-label="选择机位"><option value=front>正面</option><option value=oblique>斜侧</option></select>
<button id=source>修前</button><button id=candidate>只读候选</button><button id=registered_reference>登记底色参照</button>
<a id=original target=_blank>打开原图 ↗</a></div>
<p id=note></p><p id=stats></p>
<div id=stage><img id=photo width=1440 height=1440 alt="同机位照片"></div>
<p><small>三态均为本机 Blender 的 1440 × 1440 原图。用上方按钮切换或按 1、2、3。斜侧按全图统计，正面只计对应选框之外。颜色更接近参照不能替代逐像素不变的要求。</small></p>
<script>
const data=__ROWS__, $=id=>document.getElementById(id), kinds=['source','candidate','registered_reference'];
let state=0;
function show(){
 const d=data[$('task').selectedIndex], view=$('angle').value, z=d.views[view], box=d.box;
 $('candidate').textContent=d.actual?'实际试稿':'只读候选';
 kinds.forEach((k,i)=>$(k).setAttribute('aria-pressed',String(i===state)));
 $('photo').src=$('original').href=d.images[view+'_'+kinds[state]];
 $('note').textContent=d.note;
 $('stats').textContent='正面选框 ('+box.x1+', '+box.y1+') 至 ('+box.x2+', '+box.y2+') · 许可纹素 '+d.count+
 ' · '+(view==='front'?'框外':'斜侧全图')+'变化 '+z.changed_pixels+' 像素，其中 '+z.closer_only+' 更近、'+z.farther_only+' 更远、'+z.mixed_channels+
 ' 通道不一致、'+z.equal_distance+' 等距。仍与参照有差异的像素共 '+z.remaining_off_reference+' 个。';
}
data.forEach(o=>$('task').add(new Option(o.name)));
kinds.forEach((k,i)=>$(k).onclick=()=>{state=i;show()});
$('task').onchange=$('angle').onchange=show;
document.addEventListener('keydown',e=>{if(['1','2','3'].includes(e.key)&&e.target.tagName!=='SELECT'){state=Number(e.key)-1;show()}});
show();
</script></html>"""


if __name__ == "__main__":
    panels = [formal("s01"), formal("s02"),
              ordinary("b_f_005/texture", "工程原框", "实际试稿已精确撤回。"),
              ordinary("b_h_003/texture", "工程半框", "实际试稿已精确撤回。斜侧有一处颜色通道方向不同。"),
              ordinary("b_t_005/holdout", "工程异处色斑", "实际试稿已另存，并在新的 Blender 进程中核验开关。")]
    text = PAGE.replace("__ROWS__", json.dumps(panels, ensure_ascii=False).replace("</", "<\\/"))
    with (ROOT / "VIEW.html").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    print(pin(ROOT / "VIEW.html"))
