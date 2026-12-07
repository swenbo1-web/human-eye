"""Draw the two independently measured cheekward sections, without filling any gaps."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def svg(case):
    source=case["baseline_wind"]["actual_087"]["toward_cheek"]["sources"]
    rows=['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="382" viewBox="0 0 900 382" role="img" aria-labelledby="t d">',
          '<title id="t">风持两份稿件的眼下至脸颊测量</title>',
          '<desc id="d">各自以起点为零，现稿前四站有读数，后四站缺测，旧稿八站可测。两稿没有经过验证的同组织对应。</desc>',
          '<rect width="900" height="382" fill="#f8fafb"/>',
          '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#1c3042">',
          '<text x="27" y="33" font-size="22" font-weight="700">风持 · 从眼下朝脸颊的 8 个站位</text>',
          '<text x="27" y="57" font-size="13">纵向数值为相对各自起点的向外高度，单位为毫米。两图采用相同刻度，取自各自的原生表面。</text>']
    for j,(key,name,color) in enumerate([("current","现稿","#08756d"),("historical","旧稿","#8a5116")]):
        pts=source[key]["trace_mm"]; n=sum(h is not None for _,h in pts)
        left=28+442*j; px=lambda x:left+46+x*91; py=lambda y:209-y*59
        rows.extend([f'<rect x="{left}" y="76" width="401" height="244" rx="8" fill="white" stroke="#cfdae0"/>',
                     f'<text x="{left+15}" y="102" font-size="16" font-weight="700">{name}　测得 {n}/{len(pts)} 站</text>'])
        for level in (1.5,1.,.5,0.,-.5):
            y=py(level);rows.extend([f'<line x1="{px(0)}" x2="{px(3.5)+6}" y1="{y}" y2="{y}" stroke="{("#9aabb6" if level==0 else "#e3e9ec")}"/>',
                                     f'<text x="{px(0)-8}" y="{y+4}" text-anchor="end" font-size="11">{level:g}</text>'])
        for x,v in pts:
            xp=px(x)
            rows.append(f'<text x="{xp}" y="261" text-anchor="middle" font-size="11">{x:g}</text>')
            if v is None:
                rows.append(f'<path d="M{xp-3.5} 281 l7 7 m0 -7 l-7 7" stroke="#676477" stroke-width="2"/>')
            else:
                rows.append(f'<circle cx="{xp}" cy="{py(v):.2f}" r="4.5" fill="{color}"><title>{name}偏移 {x:g} mm，相对高度 {v:.4f} mm</title></circle>')
        rows.extend([f'<text x="{left+12}" y="290" font-size="11" fill="#676477">缺测</text>',
                     f'<text x="{left+202}" y="308" text-anchor="middle" font-size="12">朝脸颊的投影距离（mm）</text>'])
    rows.extend(['<text x="28" y="345" font-size="13">圆点为实测站位。× 标在独立的缺测行，不能按零高度或光滑延长线解释。</text>',
                 '<text x="28" y="368" font-size="13">两稿同组织对应 0/81。旧稿几何虽可量，其皮肤材质身份未登记。图中没有理想曲面或修形目标。</text>',
                 '</g></svg>'])
    return ("\n".join(rows)+"\n").encode("utf8")


if __name__=="__main__":
    data=svg(json.loads((HERE/"CASEBOOK.json").read_bytes()))
    (HERE/"WIND_STATIONS.svg").write_bytes(data)
