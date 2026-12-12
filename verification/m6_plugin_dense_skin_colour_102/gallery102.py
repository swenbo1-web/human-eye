"""A read-only viewer for linked originals. No thumbnails or changed PNG files."""
from pathlib import Path
import json
import sys
from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'m6_plugin_colour_protection_choice_101'))
import gallery101 as old
from intake101 import pin, read, checked, emitted

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")
old.ROOT = old.gallery100.ROOT = ROOT


def write(out, data):
    path = ROOT / out
    if path.exists():
        assert read(path)==data
    else:
        with path.open('x',encoding="utf8",newline="\n") as f:
            json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)
    return pin(path)


def panel_view(p):
    # Choose only the viewport scroll offset. Actual displayed files stay untouched.
    p["centers"]={}
    for cam in ("front","oblique"):
        a,b=[ROOT/p["images"][cam+"_"+stage] for stage in ("source","registered_reference")]
        with Image.open(a) as before, Image.open(b) as ref:
            assert before.size == ref.size == (1440,1440)
            box=ImageChops.difference(before.convert("RGB"),ref.convert("RGB")).getbbox()
            if box is None:
                box=(0,0,1440,1440)
            p["centers"][cam]=[(box[0]+box[2])//2,(box[1]+box[3])//2]
    return p


def main():
    base=ROOT/"consumer"
    tasks=read(base/"INPUT_FROZEN.json")
    frames={}
    panels=[old.ordinary("b_save_001/texture","工程 · 保留稿","固定框。已另存并经独立 Blender 重开核验。"),
            old.ordinary("b_revert_001/texture","工程 · 撤回前","第二份副本。显示撤回前的实稿，现场已恢复原值。")]
    for i,title in enumerate(("普通题","严格题")):
        leaf=base/"m001"/tasks["slots"][i]
        frame=emitted(leaf)
        assert frame['original_user']==tasks['manifest']['prompts'][i]
        frames[f"s0{i+1}"]=frame
        panels.extend(old.natural(leaf,title))
    for case,name,note in [
        ("foreground","工程 · 局部遮挡","遮挡只覆盖一个纹素的一角，整枚纹素保留原值。"),
        ("shared","工程 · 共享贴图","许可外使用者保留原图。")]:
        panels.append(old.ordinary(f"b_{case}_001/{case}",name,note))
    write("intake/FORMAL_FRAMES.json",frames)
    panels=[panel_view(v) for v in panels]
    page=old.gallery100.PAGE.replace("第 100 轮","第 102 轮").replace("皮肤底色 · 同机位原图","Artec Face · 眼下底色对照")
    page=page.replace("许可纹素","候选纹素").replace(
        "<div id=stage>",'<div><button id=fit>适窗</button><button id=native>原尺寸</button><button id=large>放大 4 倍</button></div><div id=stage>').replace(
        '#stage{background:#101719}', '#stage{background:#101719;max-height:67vh;overflow:auto}#stage img{max-width:none}').replace(
        "用上方按钮切换或按 1、2、3。","可按 1、2、3 查看修前、试稿或候选、参照。切换机位后放大可定位色差。")
    page=page.replace('show();\n</script>',"""let zoom=0;
function center(){
 const stage=$('stage'), image=$('photo');
 image.style.width=zoom?(1440*zoom)+'px':'';
 image.style.imageRendering=zoom>1?'pixelated':'auto';
 if(zoom){
  const pos=data[$('task').selectedIndex].centers[$('angle').value];
  stage.scrollTo(Math.max(0,pos[0]*zoom-stage.clientWidth/2), Math.max(0,pos[1]*zoom-stage.clientHeight/2));
 }else stage.scrollTo(0,0);
}
$('fit').onclick=()=>{zoom=0;center()};
$('native').onclick=()=>{zoom=1;center()};
$('large').onclick=()=>{zoom=4;center()};
$('task').onchange=$('angle').onchange=()=>{show();center()};
show();center();
</script>""")
    page=page.replace("</small></p>",'''</small></p>
<p><small>扫描来自 Artec Group inc. 的 <a href="https://www.artec3d.com/3d-models/face">Face</a>
 · <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>。本地副本接回原贴图，制备受控色斑、测试恢复并重渲。</small></p>''')
    page=page.replace("__ROWS__",json.dumps(panels,ensure_ascii=False).replace("</","<\\/"))
    target=ROOT/"VIEW.html"
    if target.exists():
        assert target.read_text(encoding="utf8")==page
    else:
        with target.open("x",encoding="utf8",newline="\n") as f:
            f.write(page)
    cases=[]
    for p in panels:
        shots=[pin(ROOT/p["images"][cam+"_"+key]) for cam in ("front","oblique")
               for key in ("source","candidate","registered_reference")]
        for row in shots:
            with Image.open(checked(row)["path"]) as img:
                img.load()
                assert img.format=="PNG" and img.size==(1440,1440)
        cases.append(dict(label=p["name"],actual=p["actual"],retained=shots))
    print(write("intake/OPENABLE.json",dict(page=pin(target),cases=cases)))


if __name__=="__main__":
    main()
