/* Offline checks. Arguments: local HTML, new directory, absolute browser binary.
   Use an existing Playwright installation and browser. No downloads. */
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const crypto = require("node:crypto");
const assert = require("node:assert/strict");

(async function validate() {
  const [file, out, program] = process.argv.slice(2);
  assert(file && out && program && [file,out,program].every(x => path.isAbsolute(x)));
  fs.mkdirSync(out);
  const browser = await chromium.launch({executablePath:program,headless:true,
    args:["--disable-background-networking","--disable-component-update","--disable-sync",
          "--no-first-run","--disable-breakpad"]});
  const counts=[];
  try {
    for (const [width,height] of [[1280,900],[390,844],[320,720]]) {
      const page=await browser.newPage({viewport:{width,height},offline:true});
      const unexpected=[];
      const base=pathToFileURL(file).href;
      page.on("pageerror", e=>unexpected.push(String(e)));
      page.on("request", r=>{if(!r.url().startsWith("data:") && r.url()!==base) unexpected.push(r.url().slice(0,50))});
      await page.goto(base,{waitUntil:"load"});
      assert.deepEqual(unexpected,[]);
      const photos=await page.evaluate(async()=>{
        const data=JSON.parse(document.getElementById("data").textContent);
        const images=[...data.seen.images,...Object.values(data.paired).map(d=>d.image)];
        return await Promise.all(images.map(async entry=>{
          const i=new Image(); i.src=entry.data; await i.decode();
          const raw=Uint8Array.from(atob(entry.data.split(",")[1]),c=>c.charCodeAt(0));
          const sum=await crypto.subtle.digest("SHA-256",raw);
          return [i.naturalWidth,i.naturalHeight,entry.sha,Array.from(new Uint8Array(sum)).map(v=>v.toString(16).padStart(2,"0")).join("")];
        }))
      });
      assert.deepEqual(photos.map(r=>r[0]),[1440,1440,640,640,640]);
      for(const [x,y,a,b] of photos){assert.equal(x,y);assert.equal(a,b)}
      const click=(group,value)=>page.locator("#"+group+" button[data-key='"+value+"']").click({timeout:4000});
      const fit=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      const capture=async name=>{
        await fit();
        await page.screenshot({path:path.join(out,name+"_"+width+".png")})
      };
      await capture("main");
      assert.equal(await page.locator("#scope .dot").count(),5);
      for(let i=0;i<5;i++){
        await page.locator("#stations button").nth(i).click();
        assert.equal(await page.locator("#scope .dot").nth(i).getAttribute("aria-pressed"),"true");
        assert((await page.locator("#station_note").textContent()).includes("图上位置"));
      }
      await click("sources","1");assert.equal(await page.locator("#scope image").getAttribute("data-sha"),photos[1][2]);
      await page.locator(".overview").click({timeout:3000});
      assert.equal(await page.locator("#scope").getAttribute("viewBox"),"0 0 1440 1440");
      await fit();
      await page.click("#overlay");assert.equal(await page.locator("#scope .dot").count(),0);
      await page.click("#overlay");await click("crop","close");await click("sources","0");
      await page.locator("#scope .dot").nth(1).press("Enter");
      assert.equal(await page.locator("#stations button").nth(1).getAttribute("aria-pressed"),"true");
      await click("pages","identity");
      for (const [i,ref] of ["none","toward","away"].entries()){
        await click("references",ref);
        assert.equal(await page.locator("#target image").getAttribute("data-sha"),photos[i+2][2]);
        assert((await page.locator("#conclusion").textContent()).includes(["未知","+0.7747","−0.7747"][i]));
        assert.equal(await page.locator("#signed rect").count(),i===0?0:5);
      }
      await capture("pair");
      await click("pages","sample");
      assert.deepEqual(await page.locator("#strata tr:last-child td").allTextContents(),
                       ["水平中心线","24 / 24","0 / 40"]);
      for(const [d,sets] of Object.entries({one:[[9,0,14],[13,3,24],[8,3,18],[8,3,16]],
                                            both:[[4,0,6],[5,0,12],[2,0,8],[2,0,6]]})){
        await click("density",d);
        for(const [i,k] of ["primary","any","adjacent","distinct"].entries()){
          await click("hit",k);
          assert.deepEqual(await page.locator("#bars b").allTextContents(),sets[i].map(v=>v+(d==="one"?" / 64":" / 32")));
        }
      }
      await capture("cases");
      await click("pages","budget");
      assert.equal(await page.locator("#dose tr").count(),6);
      assert((await page.locator("#dose").textContent()).includes("0.093603"));
      assert.equal(await page.locator("#edgeBars .barrow b").nth(2).textContent(),"0.713°");
      await click("edgeType","inside");
      assert.equal(await page.locator("#edgeBars .barrow b").nth(2).textContent(),"1.812°");
      await click("edgeType","ring");
      await fit();await click("pages","footprint");
      assert.deepEqual(unexpected,[]);
      counts.push({width,height,photos:photos.map(p=>p[2]),stations:5,reference_modes:3,
                   hit_modes:8,dose_rows:6,edge_modes:2,page_errors:unexpected,offline:true});
      await page.close();
    }
  } finally {await browser.close()}
  const result={sha256:crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex"),browsers:counts};
  fs.writeFileSync(path.join(out,"VERIFIED.json"),JSON.stringify(result,null,2),{flag:"wx"});
  console.log(JSON.stringify({sha256:result.sha256,passed:counts.length}));
})().catch(e=>{console.error(e);process.exitCode=1});
