"""Test all comparison pairs in a sandboxed frame in a private headless browser."""
from html import escape
from pathlib import Path
import subprocess
import tempfile
import time

from make_view import DEST

test="""
<script>
(async()=>{
  const root=document.getElementById('m6-eye-091');
  const g=s=>root.querySelector(s),pick=g('[data-case]'),zoom=g('[data-zoom]'),split=g('[data-split]');
  let count=0;
  parent.postMessage('testing','*');
  for(const opt of pick.options){
    pick.value=opt.value; pick.dispatchEvent(new Event('change'));
    const images=[g('[data-left]'),g('[data-right]')];
    await Promise.all(images.map(i=>i.decode()));
    if(images.some(i=>i.naturalWidth!==480||i.naturalHeight!==360)||images[0].src===images[1].src)throw Error('source');
    const ctx=document.createElement('canvas').getContext('2d');
    ctx.canvas.width=480;ctx.canvas.height=360;
    const fingerprints=images.map(i=>{
      ctx.drawImage(i,0,0);
      return ctx.getImageData(0,0,480,360).data.reduce((h,x)=>Math.imul(h^x,16777619)>>>0,2166136261);
    });
    if(fingerprints[0]===fingerprints[1])throw Error('pixels');
    count++;
  }
  split.value=23;split.dispatchEvent(new Event('input'));
  zoom.checked=true;zoom.dispatchEvent(new Event('change'));
  if(!g('.left').style.clipPath.includes('77%')||!g('.scene').classList.contains('enlarged')||g('[data-value]').value!=='23%')throw Error('controls');
  parent.postMessage('view-check-'+count,'*');
})().catch(e=>parent.postMessage('bad-'+String(e),'*'));
</script>
"""

with tempfile.TemporaryDirectory(prefix="hefe-091-view-") as temp:
    d=Path(temp)
    f=d/"check.html"
    embedded=escape('<meta charset="utf-8">'+DEST.read_text(encoding="utf-8")+test,quote=True)
    f.write_text('<meta charset="utf-8"><body><script>addEventListener("message", e=>{if(e.source===document.querySelector("iframe").contentWindow)document.body.dataset.result=e.data})</script><iframe sandbox="allow-scripts" srcdoc="'+embedded+'"></iframe>',encoding="utf-8")
    chrome=Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
    if not chrome.is_file():
        chrome=Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    assert chrome.is_file()
    args=[str(chrome),"--headless","--disable-gpu","--disable-background-networking","--disable-extensions","--disable-sync",
          "--disable-component-update","--no-first-run","--no-default-browser-check","--user-data-dir="+str(d/"profile"),
          "--remote-debugging-address=127.0.0.1","--remote-debugging-port=0",f.as_uri()]
    with subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as browser:
        try:
            address=d/"profile/DevToolsActivePort"
            for _ in range(200):
                if address.exists():
                    break
                time.sleep(.05)
            port,endpoint=address.read_text().splitlines()[:2]
            probe="""
            const root='http://127.0.0.1:'+process.argv[1];
            const connect=async url=>{const ws=new WebSocket(url);await new Promise((ok,no)=>{ws.onopen=ok;ws.onerror=no});return ws};
            const browser=await connect('ws://127.0.0.1:'+process.argv[1]+process.argv[2]);
            try {
              const pages=await (await fetch(root+'/json/list')).json();
              const tab=pages.find(p=>p.type==='page'&&p.url.includes('check.html'));
              const ws=await connect(tab.webSocketDebuggerUrl);
              const answer=new Promise(resolve=>ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id===1)resolve(m.result)});
              const expression=`new Promise(resolve=>{
                const done=()=>{const x=document.body?.dataset.result;if(x&&(x.startsWith('view-check-')||x.startsWith('bad-')))resolve(x)};
                done();const obs=new MutationObserver(done);obs.observe(document.documentElement,{attributes:true,subtree:true});
                setTimeout(()=>resolve('timeout-'+document.body?.dataset.result),15000);
              })`;
              ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression,returnByValue:true,awaitPromise:true}}));
              const result=await answer; console.log(result.result.value);ws.close();
              if(result.result.value!=='view-check-5')process.exitCode=1;
            } finally {browser.send(JSON.stringify({id:2,method:'Browser.close'}))}
            """
            result=subprocess.run(["node","--input-type=module","-e",probe,port,endpoint],capture_output=True,timeout=35)
            assert result.returncode==0 and b"view-check-5" in result.stdout,(result.stdout,result.stderr)
        finally:
            try:
                browser.wait(timeout=5)
            except subprocess.TimeoutExpired:
                browser.terminate()
print("PASS 5 image pairs, 480 x 360 lossless crops, split and zoom")
