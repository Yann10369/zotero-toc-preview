// Loaded only by the isolated test profile, never by the installed plugin.
const base = PathUtils.profileDir;
const path = name => PathUtils.join(base, name);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const log = line => IOUtils.writeUTF8(path("result.txt"), line + "\n", {mode:"appendOrCreate"});
const selector = "#toc-preview-outline";
async function check(test, label) {
  for (let i=0; i<80; i++) {
    if (test()) return log("PASS " + label);
    await sleep(50);
  }
  throw new Error(label);
}

async function sample(name) {
  const item = await Zotero.Attachments.importFromFile({file:path(name+".pdf"),title:name});
  const reader = await Zotero.Reader.open(item.id);
  await reader._initPromise;
  await reader._internalReader._primaryView.initializedPromise;
  const doc = reader._iframeWindow.document;
  const ui = reader._internalReader;
  ui.toggleSidebar(true);
  await check(() => doc.getElementById("viewOutline"), name+" mounted");
  doc.getElementById("viewOutline").click();
  const button = () => doc.querySelector(selector);
  await check(() => button()?.getBoundingClientRect().height>0, name+" shortcut visible");
  const sidebar = doc.getElementById("sidebarContainer");
  const list = doc.getElementById("sidebarContent");
  await check(() => {
    const bottomGap = sidebar.getBoundingClientRect().bottom - button().getBoundingClientRect().bottom;
    return button().previousElementSibling===list && button().parentElement===sidebar &&
      list.getBoundingClientRect().bottom<=button().getBoundingClientRect().top &&
      bottomGap >= 0 && bottomGap <= 8;
  }, name+" shortcut fixed below the scrollable list at bottom");
  return {item,reader,doc,ui,button};
}

async function pointer(sample, node, count=2, leftOffset=null, modifiers=0) {
  const frame = sample.reader._iframe.getBoundingClientRect();
  const box = node.getBoundingClientRect();
  const x = frame.left + box.left + (leftOffset ?? box.width / 2);
  const y = frame.top + box.top + box.height / 2;
  await clickAt(sample,x,y,count,modifiers);
}

async function clickAt(sample,x,y,count=2,modifiers=0) {
  for (let i=1; i<=count; i++) {
    for (const type of ["mousedown","mouseup"]) {
      sample.reader._window.windowUtils.sendMouseEvent(type, x, y, 0, i, modifiers);
    }
    await sleep(65);
  }
  await sleep(120);
}

const pdfFrame = (sample, pane="primary") => sample.doc.querySelector("#"+pane+"-view > iframe");
const isClosed = sample => !sample.doc.getElementById("sidebarContainer") &&
  !sample.doc.body.classList.contains("sidebar-open");

async function rightEdge(sample,pane="primary",gap=6,count=2,modifiers=0) {
  const frame = pdfFrame(sample,pane);
  const viewer = frame.contentDocument.getElementById("viewerContainer");
  const edge = viewer.getBoundingClientRect().left + viewer.clientLeft + viewer.clientWidth;
  await pointer(sample,frame,count,edge-gap,modifiers);
}

async function backgroundChecks(sample) {
  const pane = sample.reader._window.ZoteroContextPane;
  const frame = pdfFrame(sample);
  const pdf = frame.contentDocument;
  const viewer = pdf.getElementById("viewerContainer");
  const app = frame.contentWindow.wrappedJSObject.PDFViewerApplication.pdfViewer;
  const rect = n => pdf.querySelector('[data-page-number="'+n+'"].page').getBoundingClientRect();
  async function hit(x,y,paper=false) {
    const node = pdf.elementFromPoint(x,y);
    if (!node || !!node.closest(".page")!==paper) throw new Error("Wrong PDF hit at "+x+","+y+" "+node?.className);
    const outer = sample.reader._iframe.getBoundingClientRect();
    const inner = frame.getBoundingClientRect();
    await clickAt(sample,outer.left+inner.left+x,outer.top+inner.top+y);
  }
  async function reset() {
    if (!isClosed(sample)) sample.doc.getElementById("sidebarToggle").click();
    if (!pane.collapsed) pane.collapsed = true;
    await sleep(250);
  }
  app.currentScale = 0.55;
  await sleep(300);
  viewer.scrollTop = 0;
  const page = rect(1);
  const y = page.top+page.height/2;
  await check(() => page.left>100 && viewer.clientWidth-page.right>100, "wide PDF margins available");
  await hit(page.left+6,y,true);
  await hit(page.right-6,y,true);
  await check(() => isClosed(sample) && pane.collapsed, "blank paper on both sides ignored");
  await hit(page.left-4,y);
  await check(() => sample.button() && pane.collapsed, "left background next to paper opens outline");
  await reset();
  await hit(rect(1).right+4,y);
  await check(() => isClosed(sample) && !pane.collapsed, "right background next to paper opens context");
  await reset();
  const gap = (rect(1).bottom+rect(2).top)/2;
  await hit(viewer.clientWidth/2-55,gap);
  await check(() => sample.button() && pane.collapsed, "gap between pages opens left pane");
  await reset();
  app.spreadMode = 1;
  await sleep(300);
  viewer.scrollTop = 0;
  await check(() => rect(1).right<rect(2).left && rect(2).top===rect(1).top, "two-page layout ready");
  await hit(rect(2).right-8,rect(2).top+55,true);
  await check(() => isClosed(sample) && pane.collapsed, "second page in a spread is protected");
  await hit(rect(2).left-2,rect(2).top+55);
  await check(() => isClosed(sample) && !pane.collapsed,"right half of spread gap opens context");
  await reset();
  app.spreadMode = 0;
  sample.ui.zoomPageWidth();
  await sleep(350);
  await hit(rect(1).left+6,180,true);
  await check(() => isClosed(sample) && pane.collapsed, "zoomed paper ignored at page width");
  await hit(rect(1).left/2,180);
  await check(() => sample.button() && pane.collapsed, "narrow background after zoom opens outline");
  await reset();
  sample.ui.zoomAuto();
  await sleep(250);
}

async function contextBackground(sample, count=2, modifiers=0) {
  const host = sample.reader._window;
  const pane = host.document.getElementById("zotero-context-pane-inner");
  const bounds = pane.getBoundingClientRect();
  const x = bounds.left + bounds.width/2;
  const y = bounds.bottom - 18;
  const node = host.document.elementFromPoint(x,y);
  await log("Right pane target: "+node.localName+"#"+node.id+"."+node.className);
  await clickAt(sample,x,y,count,modifiers);
}

async function contextChecks(sample) {
  const host = sample.reader._window;
  const pane = host.ZoteroContextPane;
  const root = host.document.getElementById("zotero-context-pane-inner");
  if (!pane.collapsed) pane.collapsed = true;
  await sleep(300);
  await rightEdge(sample,"primary",5,1);
  await rightEdge(sample,"primary",6,2,1);
  await check(() => pane.collapsed, "right pane ignores single and modified clicks");
  await rightEdge(sample);
  await check(() => !pane.collapsed && root.getBoundingClientRect().width>0 && sample.button(),
    "right edge opens context pane with left sidebar still open");
  await sleep(450);
  await rightEdge(sample);
  await check(() => !pane.collapsed, "right edge does not close an open context pane");
  const field = Array.from(root.querySelectorAll("editable-text")).find(n=>n.getBoundingClientRect().height>0);
  if (!field) throw new Error("No visible metadata field");
  const rect = field.getBoundingClientRect();
  await clickAt(sample,rect.left+rect.width/2,rect.top+rect.height/2);
  await check(() => !pane.collapsed, "double click on metadata does not collapse");
  await contextBackground(sample,1);
  await contextBackground(sample,2,1);
  await check(() => !pane.collapsed,"single and modified pane clicks ignored");
  await contextBackground(sample);
  await check(() => pane.collapsed && sample.button(),"blank item pane closes only right sidebar");
  await rightEdge(sample);
  await check(() => !pane.collapsed, "right pane reopens");
  pane.context.mode = "notes";
  await sleep(400);
  await contextBackground(sample);
  await check(() => pane.collapsed, "notes background closes right pane");
  await rightEdge(sample);
  await check(() => !pane.collapsed && pane.context.mode==="notes","reopening preserves notes mode");
  pane.context.mode = "item";
  pane.collapsed = true;
  await sleep(250);
}

async function openFromEdge(sample, view, pane="primary") {
  await pointer(sample,pdfFrame(sample,pane),2,6);
  await check(() => sample.doc.getElementById(view)?.getAttribute("aria-selected")==="true",
    pane+" left edge restores "+view);
}

async function reopen(sample, view) {
  sample.doc.getElementById("sidebarToggle").click();
  await check(() => sample.doc.getElementById(view)?.getAttribute("aria-selected")==="true",
    "native toggle restores "+view);
}

function currentPage(sample) {
  return sample.doc.querySelector("#primary-view iframe").contentWindow
    .wrappedJSObject.PDFViewerApplication.pdfViewer.currentPageNumber;
}

async function run() {
  await Zotero.uiReadyPromise;
  await sleep(500);
  if (Zotero.DataDirectory.dir !== path("test-library")) throw new Error("Wrong data directory");
  const {AddonManager} = ChromeUtils.importESModule("resource://gre/modules/AddonManager.sys.mjs");
  const addon = await AddonManager.getAddonByID("toc-preview@local.zotero");
  await check(() => addon?.isActive, "active XPI "+addon?.version);
  const win = Zotero.getMainWindow();
  win.resizeTo(1280,850);
  const empty = await sample("empty");
  await sleep(200);
  await contextChecks(empty);
  const area = empty.doc.getElementById("sidebarContent");
  await pointer(empty, area, 1);
  await check(() => empty.button(), "single click keeps sidebar open");
  await pointer(empty, area);
  await check(() => !empty.doc.getElementById("sidebarContainer"), "double click on empty outline closes sidebar");
  await pointer(empty,pdfFrame(empty),1,5);
  await check(() => isClosed(empty), "single edge click ignored");
  await backgroundChecks(empty);
  await pointer(empty,pdfFrame(empty),2,6,1);
  await check(() => isClosed(empty), "modified double click ignored");
  await openFromEdge(empty,"viewOutline");
  await pointer(empty,pdfFrame(empty),2,6);
  await check(() => empty.button(), "PDF clicks do not toggle an open sidebar");
  for (const id of ["viewAnnotations","viewThumbnail","viewOutline"]) {
    empty.doc.getElementById(id).click();
    await check(() => !!empty.button() === (id==="viewOutline"), id+" visibility");
    if (id==="viewAnnotations") {
      await pointer(empty, empty.doc.getElementById("sidebarContent"));
      await check(() => !empty.doc.getElementById("sidebarContainer"), "annotations background closes");
      await openFromEdge(empty,id);
    }
    if (id==="viewThumbnail") {
      await check(() => empty.doc.querySelectorAll(".thumbnail")[1]?.offsetHeight, "thumbnails ready");
      await pointer(empty, empty.doc.querySelectorAll(".thumbnail")[1]);
      await check(() => !empty.doc.getElementById("sidebarContainer") && currentPage(empty)===2,
        "thumbnail navigates and closes");
      await openFromEdge(empty,id);
      await check(() => currentPage(empty)===2, "reopening leaves the page unchanged");
    }
  }
  empty.ui.toggleSidebar(false);
  await check(() => !empty.button(), "sidebar hidden");
  await addon.disable();
  await sleep(200);
  await pointer(empty,pdfFrame(empty),2,6);
  await check(() => isClosed(empty), "edge gesture removed on disable");
  await rightEdge(empty);
  await check(() => win.ZoteroContextPane.collapsed, "right edge removed on disable");
  await addon.enable();
  await sleep(250);
  await openFromEdge(empty,"viewOutline");
  await check(() => empty.doc.querySelectorAll(selector).length===1, "re-enable with sidebar closed");
  empty.ui.toggleSidebar(false);
  await check(() => isClosed(empty),"closed before split");
  empty.ui.toggleVerticalSplit(true);
  await check(() => pdfFrame(empty,"secondary")?.classList.contains("loaded"),"second PDF loaded");
  await empty.ui._secondaryView.initializedPromise;
  await pointer(empty,empty.doc.querySelector(".split-view-resizer"));
  await check(() => isClosed(empty) && win.ZoteroContextPane.collapsed, "split divider ignored");
  await rightEdge(empty,"primary");
  await check(() => empty.button() && win.ZoteroContextPane.collapsed, "left half background beside divider opens left");
  empty.ui.toggleSidebar(false);
  await check(() => isClosed(empty), "left pane closed again");
  await pointer(empty,pdfFrame(empty,"secondary"),2,6);
  await check(() => isClosed(empty) && !win.ZoteroContextPane.collapsed, "right half background beside divider opens right");
  await contextBackground(empty);
  await check(() => win.ZoteroContextPane.collapsed, "right pane closed again");
  await rightEdge(empty,"secondary");
  await check(() => !win.ZoteroContextPane.collapsed && isClosed(empty),
    "right pane opens from outer split edge while left pane stays closed");
  await contextBackground(empty);
  await check(() => win.ZoteroContextPane.collapsed, "right pane closes in split view");
  empty.ui.toggleHorizontalSplit(true);
  await check(() => pdfFrame(empty,"secondary")?.getBoundingClientRect().left===0,
    "lower pane reaches outer edge");
  await openFromEdge(empty,"viewOutline","secondary");
  empty.ui.disableSplitView();
  empty.ui.toggleSidebar(false);
  await check(() => isClosed(empty), "closed before PDF reload");
  const oldFrame=pdfFrame(empty);
  await empty.reader.reload();
  await check(() => pdfFrame(empty)!==oldFrame && pdfFrame(empty)?.classList.contains("loaded"),
    "reloaded PDF has a new iframe");
  await empty.ui._primaryView.initializedPromise;
  await openFromEdge(empty,"viewOutline");
  const book = await sample("book");
  await check(() => book.doc.querySelector("#outlineView li"), "native bookmarks still present");
  await sleep(350);
  const list = book.doc.getElementById("sidebarContent");
  const initial = book.button().getBoundingClientRect().top;
  const last = list.querySelector("#outlineView > ul > li:last-child");
  if (!last) throw new Error("Missing final top-level bookmark");
  // Initial PDF navigation scrolls the active chapter into view asynchronously.
  // Wait for the real scroll range, then check geometry in the same frame.
  await check(() => list.scrollHeight > list.clientHeight, "long outline is scrollable");
  list.scrollTop = list.scrollHeight;
  const atBottom = list.scrollTop > 0 && list.scrollHeight-list.clientHeight-list.scrollTop < 1 &&
    book.button().getBoundingClientRect().top===initial &&
    last.getBoundingClientRect().bottom<=book.button().getBoundingClientRect().top;
  if (!atBottom) throw new Error("Last bookmark or bottom button is misplaced");
  await log("PASS bottom shortcut stays fixed and never covers last bookmark");
  list.scrollTop = 0;
  await sleep(150);
  const parent = book.doc.querySelector("#outlineView .item.expandable");
  const expanded = parent.classList.contains("expanded");
  await pointer(book, parent.querySelector(".title"));
  await check(() => book.button() && parent.classList.contains("expanded")!==expanded,
    "double click on parent still toggles child bookmarks");
  const leaf = book.doc.querySelector("#outlineView > ul > li:nth-child(3) .title");
  await pointer(book,leaf);
  await check(() => !book.doc.getElementById("sidebarContainer") && currentPage(book)===3,
    "leaf bookmark navigates and closes");
  await reopen(book,"viewOutline");
  await check(() => book.doc.querySelectorAll(selector).length===1, "one shortcut after reopening");
  await sleep(300);
  const bitmap = await win.browsingContext.currentWindowGlobal.drawSnapshot(null,1,"white");
  const canvas = win.document.createElementNS("http://www.w3.org/1999/xhtml","canvas");
  canvas.width=bitmap.width; canvas.height=bitmap.height;
  canvas.getContext("2d").drawImage(bitmap,0,0);
  bitmap.close();
  const blob = await new Promise(resolve=>canvas.toBlob(resolve));
  await IOUtils.write(path("sidebar.png"),new Uint8Array(await blob.arrayBuffer()));
  const original = Zotero.Utilities.Internal.exec;
  const calls = [];
  let done;
  const hold = new Promise(resolve => {done=resolve;});
  Zotero.Utilities.Internal.exec = (exe,args) => {calls.push([exe,...args]);return hold;};
  try {
    book.button().click();
    book.button().click();
    await check(() => calls.length===1 && empty.button()?.disabled && book.button().disabled,
      "one launch, both shortcuts disabled while busy");
    const src = await book.item.getFilePathAsync();
    await check(() => calls[0][4]===src && calls[0][3].endsWith("toc-preview@local.zotero.xpi") &&
      calls[0][5]==="edit", "current reader attachment passed to preview");
    done();
    await check(() => !book.button().disabled && !empty.button().disabled, "restored after closing preview");
    empty.button().click();
    const other = await empty.item.getFilePathAsync();
    await check(() => calls[1]?.[4]===other, "second tab uses its own PDF");
  } finally {done();Zotero.Utilities.Internal.exec=original;}
  await addon.disable();
  await check(() => !empty.button() && !book.button(), "removed on disable");
  await pointer(book,book.doc.querySelector(".sidebar-toolbar"));
  await check(() => book.doc.getElementById("sidebarContainer"), "no gesture after disable");
  await addon.enable();
  await check(() => [empty,book].every(x=>x.doc.querySelectorAll(selector).length===1), "one button per open reader");
  await log("DONE");
}
function startup() {
  if (!PathUtils.filename(base).startsWith("ztoc-shortcut-")) return;
  run().catch(async e=>{
    for (const line of Services.console.getMessageArray().filter(m=>/toc-preview|bootstrap.js/i.test(m.message)).slice(-6)) {
      await log(line.message.slice(0,360));
    }
    await log("ERROR "+e+" "+e.stack);
  }).finally(async()=>{
    await sleep(450);
    Services.startup.quit(Components.interfaces.nsIAppStartup.eAttemptQuit);
  });
}
function install() {}
function shutdown() {}
function uninstall() {}
