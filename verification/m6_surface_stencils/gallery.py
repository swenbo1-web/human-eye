"""Static evidence viewer. References actual pictures, no resized derivatives on disk."""
from pathlib import Path
import json,sys,hashlib
HERE=Path(__file__).resolve().parent

PAGE="""<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>下睑局部试修 · 同机位复看</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:clamp(14px,3vw,54px);max-width:1640px;color:#162326;background:#f4f3ef;font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
header,nav,section,footer{display:flex;gap:1.2em;flex-wrap:wrap;align-items:center;justify-content:space-between}
h1{font-size:clamp(22px,3vw,36px);letter-spacing:-.03em;margin:.2em 0;font-weight:600}p,figure{margin:0}
header p{max-width:40em;font-size:15px}small,.note{font-size:14px;color:#59696b}
nav{margin:18px auto;gap:12px}nav div{display:flex;gap:6px;flex-wrap:wrap}
button{padding:8px 14px;min-height:44px;color:inherit;background:transparent;border:1px solid #9cacac;border-radius:6px;font:inherit;cursor:pointer}
button[aria-pressed=true]{background:#143f45;color:#fff;border-color:#143f45;font-weight:600}
a{color:#09645f;text-underline-offset:4px}
main{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
figure{min-width:0}figure img{background:#b9bebe;display:block;width:100%;aspect-ratio:1;cursor:zoom-in}
figcaption{display:flex;gap:6px;justify-content:space-between;align-items:baseline;margin-bottom:8px}
section{align-items:baseline;margin:18px 0 6px;padding-block:14px;border-block:1px solid #a1b5b5;gap:8px}
section span{display:flex;gap:.5em;flex-wrap:wrap;align-items:baseline}
b{font-size:clamp(17px,1.8vw,24px);font-weight:500;font-variant-numeric:tabular-nums}
footer{gap:6px;margin-top:18px}#file{font-weight:600}
@media(max-width:760px){main{grid-template-columns:1fr}main figure{width:100%;max-width:520px;margin:auto}nav div button{padding:6px 10px}}
</style></head><body>
<header><div><small>M6　/　曲面研究　·　Blender 5.2.1</small><h1>下睑局部试修</h1></div>
<p>三张图使用相同机位和显示设置。最右一张来自未施加损伤的原形，估算时没有提供给算法。点击任一张图可打开原尺寸 PNG。</p></header>
<nav aria-label="查看样本">
<div id="specimen" role="group" aria-label="位置"><button data-name="clear">开发例 · 宽起伏</button><button data-name="boundary">边缘难例 · 仍有残差</button></div>
<div id="views" role="group" aria-label="机位"><button data-view="front">正面近景</button><button data-view="angle">斜侧近景</button><button data-view="full">全脸</button></div>
</nav>
<main>
<figure><figcaption>修前 <small>形态键 0</small></figcaption><a target="_blank" rel="noopener"><img alt="当前受控损伤"></a></figure>
<figure><figcaption>试稿 <small>形态键 1</small></figcaption><a target="_blank" rel="noopener"><img alt="条件试修结果"></a></figure>
<figure><figcaption>未损原形 <small>仅评分</small></figcaption><a target="_blank" rel="noopener"><img alt="未损伤对照"></a></figure>
</main>
<section aria-live="polite"><span>移动点数 <b id="moved"></b></span><span>投影区域高度 RMS（毫米） <b id="rms"></b></span>
<span>至少一通道误差增大 <b id="worse"></b></span></section>
<p id="explain"></p>
<p class="note">RMS 取固定区域的原生点和三角形，按修前对角线积分。颜色以未损原形为参照，逐像素比较 800 × 800 的 Workbench 原图。两套测试均未取得产品外观资格。</p>
<footer><a id="file"></a><span>在网格的形态键里切换 <b style="font-size:inherit">Conditional repair</b>。只含研究副本。</span>
<a href="photos_001/FRAMES.json">原图与相机记录</a></footer>
<script>
const meta=__METRICS__;
const byId=k=>document.getElementById(k);
let nameKey="clear",view="front";
function paint(){
  const q=meta[nameKey],state=q[view];
  for(const b of document.querySelectorAll('button[data-name]'))b.setAttribute('aria-pressed',String(nameKey===b.dataset.name));
  for(const b of document.querySelectorAll('button[data-view]'))b.setAttribute('aria-pressed',String(view===b.dataset.view));
  document.querySelectorAll('main a').forEach((a,k)=>{
    const url='photos_001/'+nameKey+'_'+view+'_'+['draft','trial','source'][k]+'.png';
    a.href=url;a.firstChild.src=url;
  });
  byId('moved').textContent=q.sites+' / 25';
  byId('rms').textContent=q.rms_before.toFixed(6)+' → '+q.rms_after.toFixed(6);
  byId('worse').textContent=state.any_channel_worse.toLocaleString('zh-CN')+' 像素';
  byId('explain').textContent=nameKey==='clear'?'中心起伏基本消除，仍有微小残差。这个动作依赖已知建模来源。':'边缘区域受到干扰。为保护法线和折角，有 9 个受损点保持原位，近景折痕明显。';
  byId('file').href='physical_001/'+nameKey+'.blend';
  byId('file').textContent='打开当前工程副本 · '+nameKey+'.blend';
}
for(const b of document.querySelectorAll('nav button'))b.onclick=()=>{
 nameKey=b.dataset.name||nameKey;view=b.dataset.view||view;paint();
};
paint();
</script></body></html>
"""


def build(root):
    data=json.loads((HERE/'RESULTS.json').read_bytes())
    book=data['photometric']
    for name,row in data['examples'].items():
        book[name].update({k:row['native'][k]for k in ('sites','rms_before','rms_after')})
    payload=json.dumps(book,sort_keys=True,allow_nan=False,separators=(',',':'))
    return PAGE.replace('__METRICS__',payload).encode('utf8')


if __name__=='__main__':
    r=Path(sys.argv[1])
    file=r/'VIEW.html'
    data=build(r)
    if '--create'in sys.argv:
        with file.open('xb')as f:
            f.write(data)
    if data!=file.read_bytes():
        raise ValueError('changed viewer')
    print(hashlib.sha256(data).hexdigest())
