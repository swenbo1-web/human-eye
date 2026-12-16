/* Verify local display, station links, original photos and exported bytes offline. */
const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const path=require("node:path");
const fs=require("node:fs");
const {createHash}=require("node:crypto");
const assert=require("node:assert/strict");
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");

(async()=>{
 const [input,folder,executablePath]=process.argv.slice(2);
 assert([input,folder,executablePath].every(f=>f&&path.isAbsolute(f)));
 fs.mkdirSync(folder);
 const browser=await chromium.launch({executablePath,headless:true,args:[
  "--disable-background-networking","--disable-component-update","--no-first-run","--disable-sync"
 ]});
 const stats=[];
 try {
  for(const [width,height] of [[1320,1060],[820,1060],[390,844],[320,680]]){
   const page=await browser.newPage({viewport:{width,height},offline:true});
   const issues=[], base=pathToFileURL(input).href;
   page.on("pageerror",e=>issues.push(e.message));
   page.on("request",r=>{if(![base].includes(r.url())&&!r.url().startsWith("data:"))issues.push(r.url())});
   await page.goto(base);
   const data=await page.locator("#evidence").evaluate(el=>JSON.parse(el.textContent));
   const joint = Object.hasOwn(data.items,"skip");
   assert.equal(joint,Object.hasOwn(data.items,"offset"));
   const empty=Object.hasOwn(data.items,"empty");
   assert.equal(Object.keys(data.items).length,14+(joint?2:0)+Number(empty));
   assert.equal(await page.locator("#examples option").count(),Object.keys(data.items).length);
   await page.locator("#raw").evaluate(el=>el.decode());
   await page.screenshot({path:path.join(folder,"screen-"+width+".png"),fullPage:true});
   const detours=[];
   let selections=0, downloads=0;
   for(const [key,item] of Object.entries(data.items)){
    await page.selectOption("#examples",key);
    await page.click('[data-view="front"]');
    await page.locator("#raw").evaluate(el=>el.decode());
    const shot=await page.evaluate(()=>{
     const $=id=>document.getElementById(id);
     return {data:$("report").textContent, link:$("download").href, picture:$("raw").src, width:$("raw").naturalWidth,
      rows:$("body").rows.length, status:$("verdict").dataset.missing, anchors:$("pins").querySelectorAll("circle").length,
      left:document.documentElement.scrollWidth-window.innerWidth,
      clipped:[...document.querySelectorAll("section,td,.stats>div,#verdict,.table,nav")].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>el.tagName)};
    });
    const n=JSON.parse(item.payload);
    if(key==="skip" || key==="empty"){
     assert.equal(n.current,null);
     assert.equal(n.estimate,null);
     assert.equal(item.calls.m6,0);
    }
    assert.deepEqual(n,JSON.parse(shot.data));
    assert.equal(hash(decodeURIComponent(shot.link.split(",")[1])),item.hash);
    assert.equal(hash(Buffer.from(shot.picture.split(",")[1],"base64")),item.photo.front);
    assert.equal(shot.width,640);
    assert.equal(shot.rows,n.current?.stations.length||0);
    assert.equal(shot.anchors,shot.rows);
    assert.equal(shot.status,String(!n.estimate));
    if(shot.left>0||shot.clipped.length)detours.push({key,overflow:shot.left,clipped:shot.clipped});
    if(width===1320){
     const transfer=page.waitForEvent("download");
     await page.click("#download");
     const download=await transfer;
     assert.equal(hash(fs.readFileSync(await download.path())),item.hash);
     await download.delete();
     downloads++;
    }
    await page.click('[data-view="oblique"]');
    const side=await page.locator("#raw").evaluate(async el=>{await el.decode();return el.src;});
    assert.equal(hash(Buffer.from(side.split(",")[1],"base64")),item.photo.oblique);
    const pins=await page.locator("#pins circle").evaluateAll(list=>list.map(el=>[Number(el.getAttribute("cx")),Number(el.getAttribute("cy"))]));
    assert.deepEqual(pins,item.pixels.oblique);
    if(key==="toward"){await page.click("#zoom");await page.screenshot({path:path.join(folder,"side-"+width+".png")});await page.click("#zoom");}
    if(n.current){
     await page.locator("[data-station]").last().click();
     const content=await page.locator("#focus").textContent();
     assert(content.includes(String(n.current.stations.at(-1).triangle)));
     selections++;
    }
   }
   for(const k of ["current","toward","away"]){
    await page.click('[data-case="'+k+'"]');
    assert.equal(await page.locator("#examples").inputValue(),k);
   }
   const result={width,issues,detours,selections,downloads};
   console.log(JSON.stringify(result));stats.push(result);
   await page.close();
  }
 } finally {await browser.close()}
 fs.writeFileSync(path.join(folder,"browser.json"),JSON.stringify(stats));
 assert(stats.every(s=>!s.issues.length&&!s.detours.length));
})().catch(e=>{console.error(e);process.exitCode=1});
