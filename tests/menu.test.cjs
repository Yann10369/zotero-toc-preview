// Run with node --test tests/menu.test.cjs. No Zotero user profile is loaded.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const code = fs.readFileSync(path.join(__dirname, "../src/bootstrap.js"), "utf8");

function create(isWin=true) {
  const calls=[], menus=new Map(), alerts=[], listeners=new Map();
  let count=0;
  const env={
    Zotero:{
      isWin, getMainWindow:()=>({alert:msg=>alerts.push(msg)}),logError:()=>{},
      MenuManager:{registerMenu(o){menus.set(o.target,o.menus[0]);return o.target;},
        unregisterMenu(id){menus.delete(id);}},
      Utilities:{Internal:{exec:async (...args)=>calls.push(args)}},
      Reader:{getByTabID:()=>null,
        registerEventListener(event,callback,id){assert.equal(id,"test");listeners.set(event,callback);},
        unregisterEventListener(event,callback){assert.equal(listeners.get(event),callback);listeners.delete(event);}},
      Prefs:{get:()=>undefined}
    },
    Components:{interfaces:{}},
    Services:{
      dirsvc:{get:()=>({path:"C:\\Home"})},
      io:{newURI:()=>({scheme:"file", QueryInterface:()=>({file:{path:"C:\\App\\Addon"}})})}
    },
    PathUtils:path.win32,
    IOUtils:{exists:async ()=>true, stat:async()=>({size:100,lastModified:count++})},
  };
  vm.createContext(env);
  vm.runInContext(code,env);
  env.startup({id:"test",rootURI:"file:///C:/App/Addon"});
  const pdf={id:1,library:{filesEditable:true},isEditable:()=>true,
    isPDFAttachment:()=>true,getFilePathAsync:async()=>"C:\\Folder\\书 (A) & B.pdf"};
  return {calls,menus,listeners,env,pdf,alerts,menu:menus.get("main/menubar/tools")};
}

test("registers two menus, starts no worker, unregisters on shutdown",()=>{
  const {calls,menus,listeners,env}=create();
  assert.equal(typeof listeners.get("renderToolbar"),"function");
  assert.equal(menus.size,2);assert.equal(calls.length,0);
  env.shutdown();assert.equal(menus.size,0);assert.equal(listeners.size,0);
});
test("no menu on unsupported systems",()=>{
  const {menus,listeners}=create(false);
  assert.equal(menus.size,0);assert.equal(listeners.size,0);
});
test("sends the attachment path as one argument in isolated mode",async()=>{
  const {menu,calls,pdf}=create();
  await menu.onCommand(null,{items:[pdf]});
  assert.deepEqual([...calls[0][1]],["-I","-B","C:\\App\\Addon",await pdf.getFilePathAsync(),"edit"]);
});
test("read-only and unknown permissions only allow a copy",async()=>{
  for (const filesEditable of [false,undefined]) {
    const {menu,calls,pdf}=create();
    pdf.library.filesEditable=filesEditable;
    await menu.onCommand(null,{items:[pdf]});
    assert.equal(calls[0][1].at(-1),"copy");
  }
});
test("ambiguous selections never start a process",async()=>{
  const {menu,calls,pdf,alerts}=create();
  await menu.onCommand(null,{items:[pdf,pdf]});
  assert.equal(calls.length,0);assert.equal(alerts.length,1);
});
test("prevents concurrent launches",async()=>{
  const {menu,calls,pdf}=create();
  await Promise.all([menu.onCommand(null,{items:[pdf]}),menu.onCommand(null,{items:[pdf]})]);
  assert.equal(calls.length,1);
});

test("missing Python shows setup help and a retry uses the configured runtime",async()=>{
  const {menu,calls,pdf,alerts,env}=create();
  const custom="C:\\Runtime\\pythonw.exe";
  env.IOUtils.exists=async file=>file===await pdf.getFilePathAsync() || file===custom;
  await menu.onCommand(null,{items:[pdf]});
  assert.equal(calls.length,0);assert.match(alerts[0],/github[.]com.*#安装/);
  env.Zotero.Prefs.get=()=>custom;
  await menu.onCommand(null,{items:[pdf]});
  assert.equal(calls[0][0],custom);
});
test("only a live matching reader reloads after a change",async()=>{
  const {menu,pdf,env}=create();
  let reloads=0;
  const reader={itemID:pdf.id,reload:async()=>reloads++};
  const run=()=>menu.onCommand(null,{items:[pdf],reader});
  await run();
  reader._isUninitialized=true;
  await run();
  reader._isUninitialized=false;
  reader.itemID++;
  await run();
  reader.itemID=pdf.id;
  env.IOUtils.stat=async()=>({size:1,lastModified:1});
  await run();
  assert.equal(reloads,1);
});
