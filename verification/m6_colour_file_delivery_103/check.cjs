// Local browser check, no network or active user profile.
const assert=require("node:assert/strict");
const fs=require("node:fs"), path=require("node:path"), {pathToFileURL}=require("node:url");
const {chromium}=require(path.join(process.env.USERPROFILE,".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
const ref=JSON.parse(fs.readFileSync(path.join(__dirname,"DELIVERY.json")));
(async()=>{
 const browser=await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking"]});
 try{
 const page=await browser.newPage();
 const errors=[];
 page.on("pageerror",e=>errors.push(String(e)));
 await page.route(/^https?:/,r=>{errors.push(r.request().url());return r.abort()});
 await page.goto(pathToFileURL(ref.view).href);
 assert.equal(await page.locator("#file").getAttribute("href"),pathToFileURL(ref.scene).href);
 let n=0;
 for(const [width,height] of [[1280,900],[395,855]]){
  await page.setViewportSize({width,height});
  for(const v of ["front","oblique"]){
   await page.click('[data-view="'+v+'"]');
   for(const z of [6,1,3,0]){
    await page.click('[data-zoom="'+z+'"]');
    const states=await page.evaluate(async()=>{
      const items=[...document.querySelectorAll("figure")];
      return Promise.all(items.map(async el=>{
        const img=el.querySelector("img");
        await img.decode();
        const box=img.parentElement.getBoundingClientRect(), r=img.getBoundingClientRect();
        return [el.querySelector("a").href,img.currentSrc,img.naturalWidth,img.naturalHeight,r.width,r.left-box.left,r.top-box.top,box.width,document.documentElement.scrollWidth];
      }));
    });
    for(const [i,k] of ["original","repaired"].entries()){
     const [link,url,w,h,pixels,,,window,sw]=states[i];
     assert.equal(link,pathToFileURL(ref.pictures[v+"_"+k].path).href);
     assert.equal(url,link);assert.equal(w,1440);assert.equal(h,1440);
     assert(Math.abs(pixels-(1440*z||window))<=1 && sw<=width);
    }
    assert.deepEqual(states[0].slice(2,7),states[1].slice(2,7));n++;
    if(z===6&&v==="front"&&process.argv[2]&&width===1280)
      await page.screenshot({path:process.argv[2],fullPage:true});
   }
  }
 }
 assert.deepEqual(errors,[]);console.log("Verified "+n+" synchronized view states with original links.");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
