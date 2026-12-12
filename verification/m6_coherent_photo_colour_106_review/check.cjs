// Read-only local check of the 106 viewer. No app, persistent profile or Blender.
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path"), crypto = require("node:crypto");
const {pathToFileURL} = require("node:url");
const {chromium} = require(path.join(process.env.USERPROFILE,".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
const local = name=>path.join(__dirname,name);
const json = name=>JSON.parse(fs.readFileSync(local(name)));
const cold=json("COLD.json"), custody=json("CUSTODY.json");
const pagePath=pathToFileURL(local("compare.html")).href;
const hash=p=>crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex");
const dir=path.dirname(cold.file), base=path.dirname(dir);
const entry=path.resolve(dir,"../../../..","intake/Compare.html");
const images=[...fs.readFileSync(entry,"utf8").matchAll(/<img [^>]*src="([^"]+)"/g)].map(m=>new URL(m[1],pathToFileURL(entry)).href);
const gallery=JSON.parse(fs.readFileSync(path.join(base,"GALLERY.json"))).value.originals_delivery.files;
const trial=JSON.parse(fs.readFileSync(path.join(base,"DRAFT_ORIGINALS.json"))).value.originals_delivery.files;
const links=custody.engineering_links;
const points={front:[1000,568],oblique:[974,568]};
function verifyFiles(){
  assert.equal(images.length,24);
  for(const url of images)assert(fs.existsSync(new URL(url)));
  assert.equal(cold.sha256,hash(cold.file));
  assert.equal(links.editable_blend,cold.file);
  const roles=[gallery[0],trial[1],gallery[2],gallery[1],trial[3],gallery[3]];
  roles.forEach((img,i)=>{
    assert.equal(images[i],pathToFileURL(img.path).href);
    assert.equal(hash(img.path),img.sha256);
  });
  assert.deepEqual([links.registered_front,links.repaired_front,links.registered_oblique,links.repaired_oblique],
    [gallery[0].path,trial[1].path,gallery[1].path,trial[3].path]);
  assert.equal(cold.lighting_controls.zero_bounces.outside,0);
  assert.equal(cold.lighting_controls.visible_colour.outside,0);
  assert.equal(Object.values(cold.gradient_before_after_worse_edges_by_changed_endpoints).reduce((a,v)=>a+v[2],0),0);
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
    for(const [width,height] of [[1440,940],[1280,900],[850,770],[768,960],[395,855],[320,710]]){
      await page.setViewportSize({width,height});
      await page.goto(pagePath);
      assert.equal((await page.locator("button[aria-pressed=true]").allTextContents()).join("/"),"正面/6×");
      assert.equal(await page.locator("#file").getAttribute("href"),pathToFileURL(cold.file).href);
      assert.equal(await page.locator("#texels").textContent(),cold.texels+" / "+(cold.texels+cold.unchanged_damaged));
      assert.equal(await page.locator("#exact").textContent(),String(cold.fully_restored));
      assert.equal(await page.locator("#unchanged").textContent(),String(cold.unchanged_damaged));
      assert.equal(await page.locator("#reduction").textContent(),(100*(1-cold.atlas_l1[1]/cold.atlas_l1[0])).toFixed(2)+"%");
      for(const [index,view] of ["front","oblique"].entries()){
        await page.click('[data-view="'+view+'"]');
        const center=points[view], s=cold.views[view].regions.whole;
        const caption=await page.locator("#diff").textContent();
        assert.equal(s.farther_only+s.mixed_channels,0);
        assert(caption.includes(" "+s.closer_only+" ")&&caption.includes(" "+s.remaining_off_reference+" "));
        for(const z of [6,1,3,10,0]){
          if(index||z!==6)await page.click('[data-zoom="'+z+'"]');
          const group=await frames(page);
          assert.equal(group.length,3);
          for(const [i,frame] of group.entries()){
            const [w,h,pixels,ph,left,top]=frame.geometry;
            assert.equal(frame.src,images[3*index+i]);
            assert.equal(frame.link,frame.src);
            assert.equal(frame.width,1440);assert.equal(frame.height,1440);
            assert(frame.scroll<=width && w>=240 && h>=128);
            assert(Math.abs(pixels-(z*1440||w))<=1 && ph===pixels);
            if(z){
              assert(Math.abs((center[0]+.5)*z+left-w/2)<=1);
              assert(Math.abs((center[1]+.5)*z+top-h/2)<=1);
            }else assert(w===h && left===0 && top===0);
            if(i){
              const a=group[i-1],b=frame;
              assert(a.geometry.every((x,j)=>Math.abs(x-b.geometry[j])<=1));
              if(width>820)assert(a.outer[2]<=b.outer[0] && a.outer[1]===b.outer[1]);
              else assert(a.outer[3]<=b.outer[1] && a.outer[0]===b.outer[0]);
            }
          }
          n++;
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
      for(const f of moved)assert(f.geometry.every((x,j)=>Math.abs(x-moved[0].geometry[j])<=1));
      assert.equal(moved[0].geometry[4]-original[0].geometry[4],19);
      assert.equal(moved[0].geometry[5]-original[0].geometry[5],-8);
      await page.click("#center");
      assert.deepEqual((await frames(page))[0].geometry,original[0].geometry);
    }
    assert.deepEqual(errors,[]);
    console.log(browser.version(),n,"aligned states checked, 7 original local links verified, 6 pan and recenter checks passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
