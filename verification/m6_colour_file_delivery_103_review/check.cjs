// Read-only local check of the 103 viewer. No app, persistent profile or Blender.
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path"), crypto = require("node:crypto");
const {pathToFileURL} = require("node:url");
const {chromium} = require(path.join(process.env.USERPROFILE,".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
const local = name=>path.join(__dirname,name);
const json = name=>JSON.parse(fs.readFileSync(local(name)));
const wire = json("WIRE.json"), cold = json("COLD.json");
const source = json("../m6_colour_file_delivery_103/QUALIFICATION.json");
const pagePath = pathToFileURL(local("compare.html")).href;
const bytes = p=>crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
function verifyFiles(){
  for(const key of ["artec","lee"]){
    const item=wire[key], row=cold[item.slot], old=source.cases[key==="artec"?0:2];
    assert.equal(row.file,item.published.saved.path);
    assert.equal(row.sha256,bytes(row.file));
    for(const link of item.literal_links){
      assert.equal(item.published[link.role].sha256,bytes(link.path));
    }
    assert.equal(row.lighting_controls.zero_bounces.outside,0);
    assert.equal(row.lighting_controls.visible_colour.outside,0);
    for(const view of ["front","oblique"]){
      const roles=[view,view==="front"?"front_preview":"target_angle_preview"];
      const [before,after]=roles.map(role=>item.published[role]);
      // Prior centers are valid only when both original photo files match the current pair.
      assert.equal(old.views[view].original_sha256,before.sha256);
      assert.equal(old.views[view].after_sha256,after.sha256);
      assert.equal(row.views[view].rgb_sha256.source,before.rgb);
      assert.equal(row.views[view].rgb_sha256.candidate,after.rgb);
    }
  }
}
async function frames(page){
  return page.evaluate(async()=>Promise.all([...document.querySelectorAll("figure")].map(async el=>{
    const img=el.querySelector("img");
    await img.decode();
    const box=img.parentElement.getBoundingClientRect(), r=img.getBoundingClientRect();
    return {src:img.currentSrc, link:el.querySelector("a").href, width:img.naturalWidth, height:img.naturalHeight,
      geometry:[box.width,box.height,r.width,r.height,r.left-box.left,r.top-box.top],
      outer:[box.x,box.y,box.right,box.bottom], scroll:document.documentElement.scrollWidth};
  })));
}
(async()=>{
  verifyFiles();
  const browser=await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking"]});
  try{
    const page=await browser.newPage(), errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("requestfailed",req=>errors.push(req.url()));
    await page.route(/^https?:/,route=>{errors.push(route.request().url());return route.abort()});
    let n=0;
    for(const [width,height] of [[1280,900],[768,960],[395,855],[320,710]]){
      await page.setViewportSize({width,height});
      await page.goto(pagePath);
      assert.equal(await page.locator("button[aria-pressed=true]").allTextContents().then(x=>x.join("/")),"Artec/正面/全图");
      for(const key of ["artec","lee"]){
        await page.click('[data-case="'+key+'"]');
        const item=wire[key], row=cold[item.slot];
        assert.equal(await page.locator("#file").getAttribute("href"),pathToFileURL(row.file).href);
        assert(await page.locator("#"+key).isVisible());
        const light=await page.locator("#light").textContent();
        assert(light.includes(" "+row.lighting_controls.studio.outside+" 个像素"));
        assert((await page.locator("#scope").textContent()).includes(" "+row.untouched_yx.length+" 个纹素"));
        assert.equal(await page.locator("#texels").textContent(),row.texels+" / 197");
        for(const view of ["front","oblique"]){
          await page.click('[data-view="'+view+'"]');
          const expected=[view,view==="front"?"front_preview":"target_angle_preview"];
          const center=source.cases[key==="artec"?0:2].views[view].point;
          const s=row.views[view].regions.whole;
          assert.equal(s.farther_only+s.mixed_channels,0);
          assert.equal(await page.locator("#better").textContent(),String(s.closer_only));
          assert.equal(await page.locator("#remaining").textContent(),String(s.remaining_off_reference));
          for(const z of [3,1,6,0]){
            await page.click('[data-zoom="'+z+'"]');
            const pair=await frames(page);
            for(const [i,k] of expected.entries()){
              const frame=pair[i], [w,h,pixels,ph,left,top]=frame.geometry;
              assert.equal(frame.src,pathToFileURL(item.published[k].path).href);
              assert.equal(frame.link,frame.src);
              assert.equal(frame.width,1440);assert.equal(frame.height,1440);
              assert(frame.scroll<=width && w>=250 && h>=130);
              assert(Math.abs(pixels-(z*1440||w))<=1 && ph===pixels);
              if(z){
                assert(Math.abs((center[0]+.5)*z+left-w/2)<=1);
                assert(Math.abs((center[1]+.5)*z+top-h/2)<=1);
              }else assert(w===h && left===0 && top===0);
            }
            const [a,b]=pair;
            assert.deepEqual(a.geometry,b.geometry);
            if(width>760)assert(a.outer[2]<=b.outer[0] && a.outer[1]===b.outer[1]);
            else assert(a.outer[3]<=b.outer[1] && a.outer[0]===b.outer[0]);
            n++;
          }
        }
      }
      const box=page.locator(".window").first();
      await box.click({position:{x:117,y:135}});
      assert(await page.locator('[data-zoom="3"][aria-pressed="true"]').isVisible());
      await page.click("#center");
      const original=await frames(page);
      await box.scrollIntoViewIfNeeded();
      const r=await box.boundingBox();
      await page.mouse.move(r.x+70,r.y+60);await page.mouse.down();
      await page.mouse.move(r.x+89,r.y+52,{steps:4});await page.mouse.up();
      const moved=await frames(page);
      assert.deepEqual(moved[0].geometry,moved[1].geometry);
      assert.equal(moved[0].geometry[4]-original[0].geometry[4],19);
      assert.equal(moved[0].geometry[5]-original[0].geometry[5],-8);
      await page.click("#center");
      assert.deepEqual((await frames(page))[0].geometry,original[0].geometry);
    }
    assert.deepEqual(errors,[]);
    console.log(browser.version(),n,"aligned states checked, 10 original local links verified, 4 pan and recenter checks passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
