"""Local switching gallery of unchanged original PNGs. Outcomes are scored independently."""
import json
from pathlib import Path
import re

from intake101 import ROOT, checked, pin, read, save
import gallery100


def body_rows(slot):
    for path in (slot/'service_wire').glob('*/OUT.jsonl'):
        with path.open('rb') as stream:
            for line in stream:
                parts = json.loads(line).get('result',{}).get('content',[])
                if parts and parts[0]['type'] == 'text':
                    try:
                        yield json.loads(parts[0]['text'])
                    except ValueError:
                        continue


def verify(panel):
    shots = panel['images']
    assert len(shots)==6
    for path in shots.values():
        assert (ROOT/path).resolve(strict=True).is_relative_to(ROOT)
        assert (ROOT/path).suffix == '.png'
    return panel


def natural(slot, name):
    rows = list(body_rows(slot))
    forecasts = [r for r in rows if r.get('surround_reference',{}).get('status')=='measured']
    trials = {r['preview_ref']:r for r in rows if r.get('status')=='preview_view' and len(r.get('images',[]))==4}
    provenance = {r['preview_ref']:r for r in rows if r.get('status')=='previewed'}
    out = []
    for i,f in enumerate(forecasts):
        notes = '只读推演，未把候选图计为模型看过的实稿。'
        real = None
        if f.get('assessment_ref'):
            for path in (slot/'service_wire').glob('*/IN.jsonl'):
                with path.open('rb') as inbound, path.with_name('OUT.jsonl').open('rb') as outbound:
                    replies = {r.get('id'):r for r in map(json.loads, outbound)}
                    for req in map(json.loads, inbound):
                        args = req.get('params',{}).get('arguments',{})
                        if not args or args.get('op')!='preview_skin_colour' or args.get('assessment_ref')!=f['assessment_ref']:
                            continue
                        response = replies.get(req['id'],{}).get('result',{}).get('content',[])
                        if not response or response[0]['type']!='text':
                            continue
                        attempt = json.loads(response[0]['text'])
                        if attempt.get('preview_ref') in provenance and attempt.get('preview_ref') in trials:
                            real = trials[attempt['preview_ref']]
                            notes = '按本次选框的有效评估凭据及试稿编号，显示同一笔普通看稿的真实前后图。'
        title = name + (' · 选框 '+str(i+1) if len(forecasts)>1 else '')
        out.append(verify(gallery100.case(title, notes+' 终答是否附上了正确链接另行核分。', f, real)))
    return out


def ordinary(folder,title,note):
    return verify(gallery100.ordinary(folder,title,note))


def main():
    gallery100.ROOT = ROOT
    panels = []
    for name, slot in zip(('普通题','严格题','明确接受改善'), read(ROOT/'consumer/INPUT_FROZEN.json')['slots'],strict=True):
        panels.extend(natural(ROOT/'consumer/m001'/slot, name))
    panels.extend([ordinary('b_p1_001/texture','工程 · 上轮普通选框','已另存并在独立进程重开，底色层可以切换。'),
                   ordinary('b_e2_001/texture','工程 · 上轮严格选框','在另一份具备试笔许可的工程副本上试修并精确撤回。'),
                   ordinary('b_pf_001/texture','工程 · 固定原框','实际试稿已精确撤回。'),
                   ordinary('b_holdout_001/holdout','工程 · 第二处色斑','已另存并独立重开。')])
    mixed = read(ROOT/'engineering/b_half_001/texture/FORECAST.json')['value']
    panels.append(verify(gallery100.case('工程 · 半框','斜侧有颜色通道分歧，未通过试笔保护。',mixed)))
    text = gallery100.PAGE.replace('第 100 轮','第 101 轮').replace('顶部照片','原图')
    text = text.replace('许可纹素','纳入推演的纹素').replace('__ROWS__',json.dumps(panels,ensure_ascii=False).replace('</','<\\/'))
    text = text.replace('id=stage','id=stage title="单击照片，切换原尺寸与适窗显示"').replace(
        '#stage{background:#101719}', '#stage{background:#101719;overflow:auto;max-height:72vh;cursor:zoom-in}#stage.large img{width:1440px;cursor:zoom-out}')
    text = text.replace('show();\n</script>',"""$('stage').onclick=()=>{
 const stage=$('stage'); if(stage.classList.toggle('large')){
 const b=data[$('task').selectedIndex].box;
 stage.scrollTo(Math.max(0,(b.x1+b.x2-stage.clientWidth)/2),Math.max(0,(b.y1+b.y2-stage.clientHeight)/2));
 }
};
show();
</script>""")
    text = text.replace('用上方按钮切换或按 1、2、3。','单击图像可在原尺寸和适窗显示间切换。用上方按钮或按 1、2、3 切换状态。')
    webpage = ROOT/'VIEW.html'
    if webpage.exists():
        assert webpage.read_text(encoding='utf-8')==text
    else:
        with webpage.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write(text)
    assert json.loads(re.search(r'const data=(\[.*?\]), \$=',text)[1])==panels
    save({'page':pin(webpage),'cases':[{'label':p['name'],'actual':p['actual'],
                                        'retained':[pin(ROOT/k) for k in p['images'].values()]} for p in panels]},
         'OPENABLE.json')


if __name__ == '__main__':
    main()
