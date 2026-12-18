"""Build an offline inspection page next to private evidence. Original images only."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,read,need,pin,verify,loaded,save,ensure_isolated,hashed,encoded
import numpy as np
import verify_photos as vp
import json

PHOTO_INDEX='f4965d03bc0e9b35a91b971c850981bbec3de6ed2dc0e82cc0cfeea0f8f783f1'
INDEX='0e53c5d483dc9527e979ee578401ae64eb5f8cb5dd3ee4362df4b320ad7a4135'
P='repeat_mix_001/128/P180v-smooth'
A='native_repair_001/42721'
X='repeat_mix_001/128/X382v-base'
Z='budget_native_001/cycle'
D='capture_pack_001/original'
FILMS={
    'P0':'mixture_photo_001/point/trial/Study-P180v-D.blend',
    'P1':'native_repair_001/rebalanced/trial/Study-P180v-D.blend',
    'X0':'x/prospect/native_W_001/X382v-base/W/trial/Study-X382v-D.blend',
    'X1':'budget_native_001/last/trial/Study-X382v-D.blend',
    'P2':'match_native_001/P180v-smooth/P180v-smooth-half-area-research.blend',
    'X2':'match_native_001/X382v-base/X382v-base-half-area-research.blend'
}


def series():
    yield ('两灯重配','P180','正面两灯一起打开时，原分配比修前偏得更远。把移动量分配给不同的点，能让同样两盏灯下的误差变小。只保证指定的两灯范围。',
           ['together','first','second','inner'],['修前','原分配','两灯重配','目标'],
           [(P,'before'),(P,'after'),(A,'after'),(P,'goal')],['P0','P1'])
    yield ('更换最后一问','X382','同样量 16 个位置，将最后一个位置从 850 换到受保护的 849。该点本身不动，读数改变了邻面的可行位移。',
           ['left','axis','right','safe'],['修前','原 16 点','换问 849','目标'],
           [(Z,'before'),(Z,'after'),(Z,'alternative'),(Z,'goal')],['X0','X1'])
    yield ('五灯反例','X382','每盏灯单独打开有连续方向保证，五盏一起仍能使正斜两个画面的误差都变大。本组沿用换问 849 的同一笔。',
           ['five','first','second','together','inner'],['修前','换问 849','目标'],
           [(X,'before'),(X,'after'),(X,'goal')],['X1'])
    yield ('低位深反号','P180','本组 80 × 80 原图记录指定局部。第一盏占 50.236% 时，目标在允许的读数区间内略有改变，8 位像素的判断就会改变。公开目标与这个受控目标须分别比较。',
           ['50236_512','51750_512','52000_512','52250_512'],['修前','两灯重配','受控目标'],
           [(D,'before'),(D,'after'),(D,'goal')],['P1'])
    yield ('公开目标对照','P180','本组和低位深反号使用同一修前和重配图，只把参照改回原公开的目标。另用同一份受控目标时结果可能反向。',
           ['50236_512','51750_512','52000_512','52250_512'],['修前','两灯重配','公开目标'],
           [(D,'before'),(D,'after'),(D,'disclosed')],['P1'])


def stats(a,b,t):
    return vp.effect(a,b,t)


def changes(ids,a,b,t,side):
    changed=np.flatnonzero(abs(a-t)!=abs(b-t))
    cells=np.asarray(ids,dtype=np.int64)[changed]
    x,y=cells%side,cells//side
    margin=side//2-min(side//2,80)
    need(np.all((x>=margin)&(x<side-margin)&(y>=margin)&(y<side-margin)))
    return np.column_stack([x-margin,y-margin,a[changed],b[changed],t[changed]]).tolist()


def gallery(root,script):
    catalog=pin(root/'photos_001/PHOTO_LEDGER.json')
    result=pin(root/'PHOTOS_RECHECK.json')
    need(catalog['sha256']==PHOTO_INDEX and result['sha256']==INDEX)
    films=loaded(catalog)
    ratings=loaded(result)['groups']
    responses=vp.unbox(HERE/'photos.json.gz',vp.ID)['groups']
    graph=[]
    links={}
    def link(p):
        path=verify(p)
        name=path.relative_to(root).as_posix()
        need('..'not in name and not path.is_symlink()and path.suffix in ('.png','.blend','.json'))
        links[name]=p
        return name
    def tables(code,role,tag):
        r=responses[code]['series'][tag]
        a=films[code]['captures'][tag][role]
        need(r['pins'][role]=={t:a[t]for t in ('bytes','sha256')})
        indices,cols=vp.recover(r)
        return r['params'],r['counts'],link(a),dict(zip(indices.tolist(),cols[role].tolist())),r['frame'][role]
    def create(title,theme,explain,modes,labels,pairs,models):
        out={}
        for mode in modes:
            for cam in ('front','oblique'):
                tag=mode+'_'+cam+'_8'
                roles=[tables(v,r,tag)for v,r in pairs]
                meta,n=roles[0][:2]
                need(all(m==meta and v==n for m,v,*_ in roles))
                files=[x[2]for x in roles]
                masks=[x[3]for x in roles]
                # The sparse sets in the two P180 image collections differ.
                # Missing rows are exactly equal within that group. Its
                # initial and reference planes are identical for both sets.
                for code,r in pairs[1:-1]:
                    for j in (0,-1):
                        cmp=tables(code,pairs[j][1],tag)
                        need(cmp[-1]==roles[j][-1])
                        masks[j].update(cmp[3])
                chart=[]
                for j,(code,r) in enumerate(pairs[1:-1],1):
                    ids=sorted(masks[j])
                    a,b,t=[np.array([d[i]for i in ids],dtype='i8')for d in (masks[0],masks[j],masks[-1])]
                    score=stats(a,b,t)
                    need(score==ratings[code][tag][r+'_'+pairs[-1][1]])
                    chart.append(dict(index=j,**score,points=changes(ids,a,b,t,int(n**.5))))
                out[tag]=dict(files=files,chart=chart,frame=int(n**.5),samples=meta['samples'],seed=meta['seed'])
        return dict(title=title,theme=theme,note=explain,modes=modes,labels=labels,rows=out,
                    assets=[link(pin(root/FILMS[t]))for t in models])
    graph.extend(create(*r)for r in series())
    extra,receipts=add_densified(root,link)
    graph.extend(extra)
    template=pin(HERE/'template.html')
    html=verify(template).read_text(encoding='utf-8')
    need(html.count('@@SCENES@@')==1)
    payload=json.dumps(graph,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    html=html.replace('@@SCENES@@',payload)
    out=root/script
    need(out.resolve().parent==root and out.suffix=='.html')
    with out.open('x',encoding='utf-8',newline='\n')as f:
        f.write(html)
    print(save(out.with_suffix('.json'),dict(view=pin(out),proof=result,previews=receipts,template=template,
                script=pin(Path(__file__)),files=links,plates=sum(len(s['rows'])for s in graph))))


def add_densified(root,link):
    import verify_carry_rgb as v
    side=vp.unbox(HERE/'carry_rgb.json.gz',v.ARCHIVE)
    raw=pin(root/'CARRY_RGB_RECHECK.json')
    records=loaded(raw)
    need(records==v.run())
    sets=[]
    for k,name,modes,assets,count in [('P180v-smooth','P180',['together','first','second','inner'],['P2'],46),
                     ('X382v-base','X382',['five','first','second','together','inner'],['X2'],45)]:
        job=side['jobs'][k]
        doc=pin(root/'carry_photo_002'/k/'IMAGES.json')
        need(job['capture']['sha256']==doc['sha256'])
        roles=loaded(doc)['results']
        rows={}
        for tag,t in job['series'].items():
            d=records['views'][k][tag]
            now=d['measures']['retained_goal']
            files=[link(roles[r][tag]['file'])for r in ('before','after','goal')]
            p=t['entries']['params']
            idx,h=vp.recover(t['entries'])
            points=changes(idx,h['before'],h['after'],h['goal'],640)
            rows[tag+'_8']=dict(files=files,chart=[dict(index=1,**now,points=points)],
                  frame=640,samples=p['samples'],seed=p['seed'])
        sets.append(dict(title=name+' 加密',theme=name,note='在实际网格上新增 '+str(count)+
            ' 个点，复用加密前的相机，形态键开关后各自从原文件重读。这里按加密后的目标计分，斜视和屏幕上的判断不由正面几何保证。',
            modes=modes,labels=['修前','加密同笔','加密目标'],rows=rows,assets=[link(pin(root/FILMS[m]))for m in assets]))
    return sets,raw


if __name__=='__main__':
    ensure_isolated()
    gallery(Path(sys.argv[1]).resolve(strict=True),sys.argv[2])
