"""Publish the measured Wind source comparison at its fixed native image scales."""
from collections import Counter
from itertools import pairwise
import math
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from analysis076 import xyz_to_pixel
from wind076 import RAW, load, receipt, write


FONT="C:/Windows/Fonts/msyh.ttc"
LINE_COLORS={"registered_horizontal":"#ff9949","longitudinal":"#ffee73"}
RING="#57e5d6"
FENCE="#7cf998"
PALETTE={"old":"#8263f4","before":"#df6843","052":"#298eb5","068":"#309368"}


def text(draw,xy,line,*,size=24,fill="white",background="#15242e"):
    font=ImageFont.truetype(FONT,size)
    x,y=xy
    l,t,r,b=draw.textbbox((x,y),line,font=font)
    if background:
        draw.rounded_rectangle((l-6,t-3,r+6,b+5),radius=6,fill=background)
    draw.text((x,y),line,font=font,fill=fill)


def image(record):
    if receipt(record["path"])!=record:
        raise ValueError("Sealed original photo changed")
    with Image.open(record["path"]) as source:
        return source.convert("RGB")


def pixels(point,camera):
    return tuple(map(float,xyz_to_pixel(point,camera)))


def bound_edges(faces,transition):
    scoped=np.isin(faces,list(transition)).all(axis=1)
    counts=Counter(tuple(sorted((int(a),int(b)))) for f in faces[scoped] for a,b in ((f[0],f[1]),(f[1],f[2]),(f[2],f[0])))
    return [edge for edge,n in counts.items() if n==1]


def overlay(record, stage, results, registration, raw_mesh):
    photo=image(record["file"])
    draw=ImageDraw.Draw(photo)
    hist=stage=="historical"
    center=np.asarray(registration["point_world"])
    ring=[pixels(center+np.asarray(row["before_mm" if hist else "current_mm"])/1000.,record) for row in results["outer_ring"]]
    draw.line([*ring,ring[0]],fill="#142834",width=7)
    draw.line([*ring,ring[0]],fill=RING,width=3)
    if not hist:
        for a,b in bound_edges(raw_mesh["triangles"],set(registration["transition_vertices"])):
            draw.line([pixels(raw_mesh["world"][k],record) for k in (a,b)],fill=FENCE,width=2)
    for key,color in LINE_COLORS.items():
        line=results["section"][key]
        if hist:
            entries=[(row.get("front"),row["proof"]=="same_native_polygon") for row in line["historical"]["projected_points"]]
        else:
            entries=[(row.get("front") or row.get("front_first"),row["status"]=="measured") for row in line["current"]["before"]["points"]]
        coords=[(pixels(hit["world"],record) if hit else None,qual) for hit,qual in entries]
        for index,((q,s),(r,t)) in enumerate(pairwise(coords)):
            if q is None or r is None: continue
            if s and t:
                draw.line((q,r),fill="#1a2633",width=7)
                draw.line((q,r),fill=color,width=3)
            elif index%2==0:
                draw.line((q,r),fill="#222222",width=6)
                draw.line((q,r),fill="white",width=2)
        x,y=coords[len(coords)//2][0]
        draw.ellipse((x-5,y-5,x+5,y+5),fill=color,outline="#1a2633",width=2)
    text(draw,(30,33),"风持换眼前  ·  作者网格与原 UV 重建" if hist else "风持 V21  ·  当前眼型",size=30)
    text(draw,(30,82),"青线为原外环，橙线为横截，黄线为纵截" if hist else "浅绿为原许可边缘投影，白虚线为当前同层未知",size=26)
    text(draw,(30,125),"中性同光照，正斜两机位均与现稿同尺度",size=24)
    return photo


def x_values(rows):
    return np.asarray([r["front"]["world"][0]*1000 if r["status"]=="measured" else np.nan for r in rows],dtype=float)


def localized_depth(values, own_endpoints):
    if own_endpoints:
        return values-np.linspace(values[0],values[-1],len(values))
    return values-values[len(values)//2]


def chart(result,path):
    canvas=Image.new("RGB",(1600,890),"#f7fafc")
    draw=ImageDraw.Draw(canvas)
    text(draw,(58,46),"风持同侧历史形状  |  两条 7 毫米截线",size=34,fill="#163044",background=None)
    for index,(key,title) in enumerate((("registered_horizontal","H  横向  ·  各用自己的端点连线"),
                                       ("longitudinal","V  纵向  ·  仅相对各自中心，当前两端未定"))):
        line=result["section"][key]
        data={k:x_values(s["points"]) for k,s in line["current"].items()}
        data["old"]=np.asarray([r["front"]["world"][0]*1000 if r["proof"]=="same_native_polygon" else np.nan
                               for r in line["historical"]["projected_points"]])
        vals={k:localized_depth(v,index==0) for k,v in data.items()}
        points=np.linspace(-3.5,3.5,57)
        plotted=[float(v) for arr in vals.values() for v in arr if np.isfinite(v)]
        vmin=math.floor(min(-.5,min(plotted))/.25)*.25
        vmax=math.ceil(max(.5,max(plotted))/.25)*.25
        a=115+index*790
        left,top,right,bottom=a,220,a+620,700
        text(draw,(left-14,145),title,size=24,fill="#123040",background=None)
        transform=lambda x,y:(left+(x+3.5)/7*(right-left),bottom-(y-vmin)/(vmax-vmin)*(bottom-top))
        for ordinate in np.arange(vmin,vmax+.001,.25 if index==0 else .5):
            p,q=transform(-3.5,ordinate),transform(3.5,ordinate)
            draw.line((p,q),fill="#8496a2" if abs(ordinate)<1e-9 else "#d9e0e5",width=2)
            text(draw,(left-78,p[1]-13),f"{ordinate:.2f}",size=16,fill="#39525e",background=None)
        draw.line((transform(0,vmin),transform(0,vmax)),fill="#85949e",width=2)
        for x in np.arange(-3.,3.01,1.):
            a1,b1=transform(x,vmin)
            text(draw,(a1-8,b1+15),str(int(x)),size=18,fill="#39525e",background=None)
        for label in ("old","before","052","068"):
            coordinates=[None if not np.isfinite(v) else transform(x,v) for x,v in zip(points,vals[label],strict=True)]
            for q,r in pairwise(coordinates):
                if q is not None and r is not None:
                    draw.line((q,r),fill=PALETTE[label],width=5 if label=="old" else 3)
        text(draw,(left-14,769),"鼻侧 ← 距中心（毫米） → 眼外侧" if index==0 else "脸颊 ← 距中心（毫米） → 下睑",size=18,fill="#39525e",background=None)
    for index,(key,name) in enumerate((("old","换眼前"),("before","V21 修前"),("052","052 存稿"),("068","068 存稿"))):
        text(draw,(65+index*207,834),name,size=21,fill=PALETTE[key],background=None)
    canvas.save(path)
    return receipt(path)


def main():
    start=perf_counter_ns()
    folder=RAW/"presentation_001";folder.mkdir(exist_ok=False)
    evidence=load(RAW/"render_002/RESULT.json")
    result=load(RAW/"analysis_001/RESULTS.json")
    intake=load(RAW/"FROZEN.json")["sources"]
    reg=load(intake["baseline_geometry_readback"]["path"])["registration"]
    documents={stage:load(record["receipt"]["path"])["views"] for stage,record in evidence.items()}
    figures={}
    with np.load(result["native_current"]["path"],allow_pickle=False) as mesh:
        for role in ("front","target_angle"):
            original=documents["historical"][role]; current=documents["current"][role]
            if any(original[k]!=current[k] for k in ("world_camera","scale","resolution")):
                raise ValueError("The stored comparison cameras differ")
            paired=Image.new("RGB",(2896,1440),"#15242e")
            keyed={"historical":original,"current":current}
            for index,(stage,record) in enumerate(keyed.items()):
                photo=overlay(record,stage,result,reg,mesh)
                paired.paste(photo,(1456*index,0))
            dest=folder/(role+"_pair.png")
            paired.save(dest)
            figures[role]={"annotated":receipt(dest),"historical_original":original["file"],"current_original":current["file"]}
    figures["sections"]=chart(result,folder/"sections.png")
    write(folder/"PRESENTATION.json",{"figures":figures,"neutral_common_rendered_geometry":True,"source":receipt(RAW/"analysis_001/RESULTS.json"),
           "wall_ns":perf_counter_ns()-start})


if __name__=="__main__": main()
