"""Plot measured, same-pose inward depth differences to the supplied prior (not a beauty render)."""
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

HERE=Path(__file__).resolve().parent
lines=json.loads((HERE/"NATIVE.json").read_bytes())["lee"]["lines"]
names=[("line_h","穿过中心的横线","鼻侧 → 外侧"),("line_v","从下睑向脸颊","下睑侧 → 脸颊侧"),
       ("line_p","平行横线","未用于选形的过渡线")]
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="490" viewBox="0 0 1160 490" role="img" aria-labelledby="title desc">',
     '<title id="title">Lee 眼下三条截线与损前皮肤的差距</title>',
     '<desc id="desc">三个图使用相同的深度与横向比例。零线表示与已登记损前稿对齐，向下越深。点为重新打开 Blender 文件后实际双视复认的位置。</desc>',
     '<rect width="1160" height="490" fill="#f8fafc"/><g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#17293c">']
def txt(x,y,s,size=15,anchor="start",color="#25394e"):
    svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}">{s}</text>')
txt(35,45,"Lee 眼下距损前形状还有多远",29)
txt(35,79,"三份场景独立重开，在同一位置量深度。零线对应损前稿，线越往下表示仍越凹。",17)
colors=["#a05e13","#176b89"]
for x,c,label in [(37,colors[0],"修前"),(156,colors[1],"工程试稿")]:
    svg.append(f'<path d="M {x} 115 h 31" stroke="{c}" stroke-width="4"/>');txt(x+39,121,label)
txt(344,121,"纵轴为场景毫米，三图同尺度；不代表人物真实毫米。",14)
allrows=[v for line in lines.values() for v in line["nominal_station_profile"]]
fold=60.
allz=[r[key]*fold for r in allrows for key in ("before_inward_U","after_inward_U") if r[key] is not None]
lo=min(0,math.floor((min(allz)+1.e-5)/.25)*.25); hi=max(.25,math.ceil((max(allz)-1.e-5)/.25)*.25)
span=math.ceil(max(abs(r["station_offset_U"]*fold) for r in allrows))
for i,(key,title,sub) in enumerate(names):
    left=54+382*i; right=left+294; top=202; bottom=365
    rows=lines[key]["nominal_station_profile"]
    txt((left+right)/2,163,title,19,"middle");txt((left+right)/2,187,sub,13,"middle","#485e70")
    X=lambda a:left+(a+span)/(2*span)*(right-left)
    Y=lambda a:top+(a-lo)/(hi-lo)*(bottom-top)
    for tick in range(round(lo/.25),round(hi/.25)+1):
        y=Y(.25*tick)
        svg.append(f'<path d="M {left} {y:.2f} H {right}" stroke="{("#718699" if tick==0 else "#dce4ea")}"/>')
        txt(left-6,y+4,f"{tick*.25:.2f}",11,"end")
    svg.append(f'<path d="M {X(0):.2f} {top} V {bottom}" stroke="#ccd7de" stroke-dasharray="3 4"/>')
    for t in (-span,0,span):txt(X(t),388,str(t),12,"middle")
    txt((left+right)/2,414,"沿截线位置（场景毫米）",13,"middle")
    for field,c,label in zip(("before_inward_U","after_inward_U"),colors,("修前","试稿")):
        draw=[];dots=[];start=True
        for r in rows:
            val=r[field]
            if val is None:
                start=True;continue
            coord=r["station_offset_U"]*fold;z=val*fold; x,y=X(coord),Y(z)
            draw.append(f"{'M' if start else 'L'}{x:.2f},{y:.2f}");start=False
            dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.7" fill="{c}"><title>{label}，位置 {coord:.3f}，向内差 {z:.4f} 场景毫米</title></circle>')
        svg.append(f'<path d="{" ".join(draw)}" stroke="{c}" fill="none" stroke-width="2.5"/>')
        svg.extend(dots)
txt(35,462,"圆点是双视均命中的采样位置，点间连线便于阅读。本图显示几何读数，照片能否看出改善需另外判断。",15)
svg.append("</g></svg>")
data=("\n".join(svg)+"\n").encode();root=ET.fromstring(data)
assert len(root.findall(".//{*}circle"))==2*sum(len(l["nominal_station_profile"]) for l in lines.values())
(HERE/"SECTIONS.svg").write_bytes(data)
