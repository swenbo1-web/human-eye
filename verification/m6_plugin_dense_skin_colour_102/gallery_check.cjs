/* Exercise the offline controls against every retained preview without opening a browser profile. */
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const dir = "D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102";
const web = fs.readFileSync(path.join(dir,"VIEW.html"), "utf8");
const receipt = JSON.parse(fs.readFileSync(path.join(dir,"intake/OPENABLE.json")));
const script = web.split("<script>")[1].split("</script>")[0];
const items = {};
let zoom = false, labels=[], key;
const ctx = {
  Option:function (name) {this.name = name;},
  document:{
    getElementById(id) {
      if (!web.includes("id="+id)) throw new Error("missing HTML element " + id);
      return items[id] ??= {
        style:{}, selectedIndex:0, value:"front", setAttribute(){}, add(o){labels.push(o.name);},
        classList:{toggle:()=>zoom=!zoom}, scrollTo(){}, clientWidth:800, clientHeight:600
      };
    },
    addEventListener(event, handler){if(event==="keydown") key=handler;}
  }
};
vm.runInNewContext(script, ctx, {timeout:1000});
let links=0;
assert.deepEqual(labels,receipt.cases.map(r=>r.label));
for (const [i, data] of receipt.cases.entries()) {
  items.task.selectedIndex=i;
  items.task.onchange();
  for (const [v,view] of ["front","oblique"].entries()) {
    items.angle.value=view;
    items.angle.onchange();
    for (const [k,name] of ["source","candidate","registered_reference"].entries()) {
      items[name].onclick();
      key({key:String(k+1),target:{tagName:"BODY"}});
      const file=path.resolve(dir,items.original.href);
      assert.equal(items.original.href,items.photo.src);
      assert.equal(file,path.resolve(data.retained[3*v+k].path));
      assert.ok(fs.existsSync(file));
      assert.ok(!items.stats.textContent.includes("undefined"));
      items.large.onclick(); assert.equal(items.photo.style.width,"5760px");
      items.native.onclick(); assert.equal(items.photo.style.width,"1440px"); items.fit.onclick();assert.equal(items.photo.style.width,"");
      links++;
    }
  }
}
console.log(JSON.stringify({labels,links,ui:"local control simulation only"}));
