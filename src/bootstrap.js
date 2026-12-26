/* global Zotero, Services, Components, PathUtils, IOUtils */
var registrations = [];
var running = false;
var packageURI;
var shortcuts = new Map();

function isPDF(item) {
  return !!(item && item.isPDFAttachment?.());
}

function startable(items) {
  return items?.length === 1 && (isPDF(items[0]) || items[0]?.isRegularItem?.());
}

function packagePath() {
  const ci = Components.interfaces;
  const uri = Services.io.newURI(packageURI);
  if (uri.scheme === "jar") {
    return uri.QueryInterface(ci.nsIJARURI).JARFile.QueryInterface(ci.nsIFileURL).file.path;
  }
  if (uri.scheme === "file") {
    return uri.QueryInterface(ci.nsIFileURL).file.path;
  }
  throw new Error("请从本地 XPI 文件安装插件。");
}

async function interpreter() {
  const home = Services.dirsvc.get("Home", Components.interfaces.nsIFile).path;
  const paths = [
    Zotero.Prefs.get("tocOCR.pythonw"),
    PathUtils.join(home, ".zotero-toc", "Scripts", "pythonw.exe"),
  ];
  for (const file of paths) {
    if (file && /[\\/]pythonw\.exe$/i.test(file) && await IOUtils.exists(file)) return file;
  }
  throw new Error("请先按安装说明创建 Python 环境，再打开插件。\nhttps://github.com/Yann10369/zotero-toc-preview#安装");
}

function syncButton(button) {
  button.disabled = running;
  if (running) button.removeAttribute("data-tabstop");
  else button.setAttribute("data-tabstop", "1");
}

function setRunning(value) {
  running = value;
  for (const [doc, {button}] of shortcuts) {
    try { syncButton(button); }
    catch (e) { shortcuts.delete(doc); Zotero.logError(e); }
  }
}

async function openPreview(context) {
  const win = Zotero.getMainWindow();
  if (running) return;
  setRunning(true);
  try {
    if (!startable(context.items)) throw new Error("请先选中一个 PDF 附件。");
    let item = context.items[0];
    if (!isPDF(item)) {
      const files = item.getAttachments().map(id => Zotero.Items.get(id)).filter(isPDF);
      if (files.length !== 1) throw new Error("请展开文献条目，直接选中一个 PDF 附件。");
      item = files[0];
    }
    const file = await item.getFilePathAsync();
    if (!file || !(await IOUtils.exists(file))) throw new Error("请先将 PDF 下载到本机。");
    const python = await interpreter();
    const before = await IOUtils.stat(file);
    const policy = item.isEditable() && item.library?.filesEditable === true ? "edit" : "copy";
    await Zotero.Utilities.Internal.exec(python, ["-I", "-B", packagePath(), file, policy]);
    const after = await IOUtils.stat(file);
    if (after.size !== before.size || after.lastModified !== before.lastModified) {
      const reader = context.reader || (context.tabID && Zotero.Reader.getByTabID(context.tabID));
      if (reader?.itemID === item.id && !reader._isUninitialized && reader.reload) {
        try { await reader.reload(); } catch (e) { Zotero.logError(e); }
      }
    }
  } catch (e) {
    Zotero.logError(e);
    win.alert("书页 · 目录识别\n\n" + (e.message || String(e)));
  } finally {
    setRunning(false);
  }
}

function addShortcut({reader, doc}) {
  // Ignore library attachment previews, which have no reader window or sidebar.
  if (reader?.type !== "pdf" || !reader._window || !doc || shortcuts.has(doc)) return;
  const win = doc.defaultView;
  const ui = doc.getElementById("reader-ui");
  if (!win || !ui || !ui.querySelector(".toolbar")) return;

  const style = doc.createElement("style");
  style.textContent = `
    #toc-preview-outline {
      display: flex; align-items: center; justify-content: center; gap: 6px;
      flex: none; min-height: 26px; padding: 3px 6px; margin: 3px 8px 5px;
      font-size: .75rem; line-height: 1.35;
      color: color-mix(in srgb, var(--fill-primary) 45%, var(--fill-secondary));
      background: transparent; border: 1px solid transparent;
      border-radius: 5px; cursor: pointer;
    }
    #toc-preview-outline:enabled:is(:hover, :focus-visible) {
      color: var(--fill-primary); background: var(--fill-quarternary);
    }
    #toc-preview-outline:enabled:active { background: var(--accent-blue30); }
    #toc-preview-outline:disabled { cursor: default; }
    #toc-preview-outline:is(:hover, :focus-visible) .mark { stroke: #e3424e; }
  `;
  const button = doc.createElement("button");
  button.id = "toc-preview-outline";
  button.type = "button";
  button.tabIndex = -1;
  button.title = "书页 · 目录识别";
  const ns = "http://www.w3.org/2000/svg";
  const icon = doc.createElementNS(ns, "svg");
  for (const [key, value] of Object.entries({
    viewBox: "0 0 32 32", width: "16", height: "16", fill: "none", stroke: "currentColor",
    "stroke-width": "2.5", "stroke-linecap": "round", "aria-hidden": "true"
  })) icon.setAttribute(key, value);
  for (const [name, d] of [
    ["frame", "M10 4H7a4 4 0 0 0-4 4v3m19-7h3a4 4 0 0 1 4 4v3M3 21v3a4 4 0 0 0 4 4h3m19-7v3a4 4 0 0 1-4 4h-3"],
    ["mark", "M10 11h12m-8 5h8m-12 5h12"]
  ]) {
    const path = doc.createElementNS(ns, "path");
    path.setAttribute("class", name);
    path.setAttribute("d", d);
    icon.append(path);
  }
  button.append(icon, "从目录页生成书签…");
  function launch() {
    if (running || reader._isUninitialized) return;
    const item = Zotero.Items.get(reader.itemID);
    return openPreview({items: [item], reader});
  }

  function plainDoubleClick(event) {
    return !event.defaultPrevented && event.button === 0 && !event.ctrlKey && !event.shiftKey &&
      !event.altKey && !event.metaKey && !reader._isUninitialized;
  }

  function closeSidebar(event) {
    if (!plainDoubleClick(event)) return;
    const target = event.target;
    if (!target.closest?.("#sidebarContainer") || !doc.body.classList.contains("sidebar-open")) return;
    // Preserve native editing, search, outline expansion and plugin controls.
    if (target.closest(
      'button, input, textarea, select, label, a, [contenteditable], [role="button"], ' +
      '.search-box, .annotation, [data-sidebar-annotation-id], #selector, ' +
      '#outlineView .toggle, #outlineView .item.expandable > .title'
    )) return;
    // The toolbar action also synchronizes Zotero's layout and sidebar preference.
    doc.getElementById("sidebarToggle")?.click();
  }

  // The context pane belongs to the main window and is shared by all its tabs.
  const host = reader._window;
  const contextRoot = reader.tabID ? host.document.getElementById("zotero-context-pane") : null;
  function activeContext() {
    return contextRoot && host.Zotero_Tabs?.selectedID === reader.tabID ? host.ZoteroContextPane : null;
  }
  function closeContextPane(event) {
    if (!plainDoubleClick(event)) return;
    const pane = activeContext();
    if (!pane || pane.collapsed) return;
    // Only accept panel backgrounds. A field, note, section header or toolbar
    // inside one of these containers keeps its own double-click behavior.
    const target = event.composedPath()[0];
    if (!target.matches?.(
      "#zotero-context-pane, #zotero-context-pane > vbox, context-pane, deck, item-details, " +
      ".zotero-view-item-container, .zotero-view-item-main, .zotero-view-item, " +
      ".zotero-view-item > [data-pane], collapsible-section, collapsible-section > .body, " +
      "notes-context, .zotero-context-notes-list, .notes-list-container, context-notes-list, " +
      "context-notes-list > div, #zotero-context-pane-sidenav"
    )) return;
    if (target.closest("note-editor, editable-text, [contenteditable], [role=button]") ||
        Array.from(target.childNodes).some(n => n.nodeType === 3 && n.nodeValue.trim())) return;
    pane.collapsed = true;
  }

  // PDF events stay inside the viewer iframe. Listen there without placing
  // anything on top of the page that could intercept clicks or scrolling.
  const views = doc.getElementById("split-view");
  const pdfFrames = "#primary-view > iframe, #secondary-view > iframe";
  function openSidebar(event) {
    if (!plainDoubleClick(event)) return;
    const viewer = event.currentTarget;
    // PDF.js paints paper, annotations and text inside .page. Only the
    // surrounding surfaces (including gaps between pages) are shortcuts.
    if (!event.target.matches?.("#viewerContainer, #viewer, .spread, .dummyPage")) return;
    const bounds = viewer.getBoundingClientRect();
    const x = event.clientX - bounds.left - viewer.clientLeft;
    const y = event.clientY - bounds.top - viewer.clientTop;
    if (x < 0 || x >= viewer.clientWidth || y < 0 || y >= viewer.clientHeight) return;

    // Compare with the whole visible reading area even in a vertical split.
    const frame = viewer.ownerDocument.defaultView?.frameElement;
    if (!frame?.isConnected || !frame.clientWidth) return;
    const box = frame.getBoundingClientRect();
    const area = views.getBoundingClientRect();
    const clickX = box.left + event.clientX * box.width / frame.clientWidth;
    const leftHalf = Math.abs(box.width - area.width) < 1
      ? x < viewer.clientWidth / 2
      : clickX < area.left + area.width / 2;
    if (leftHalf) {
      if (!doc.body.classList.contains("sidebar-open")) doc.getElementById("sidebarToggle")?.click();
    } else {
      const pane = activeContext();
      if (pane?.collapsed) pane.collapsed = false;
    }
  }
  function bindViewer(frame) {
    frame.contentDocument?.getElementById("viewerContainer")?.addEventListener("dblclick", openSidebar);
  }
  function onViewerLoad(event) {
    if (event.target.matches?.(pdfFrames)) bindViewer(event.target);
  }

  // Zotero 10 remounts the sidebar. While closed wait for its open signal,
  // then narrow the observer to the sidebar host and the selected tab.
  const observer = new win.MutationObserver(sync);
  function sync() {
    observer.disconnect();
    const sidebar = doc.getElementById("sidebarContainer");
    if (!sidebar) {
      button.remove();
      observer.observe(doc.body, {attributes: true, attributeFilter: ["class"]});
      if (doc.body.classList.contains("sidebar-open")) {
        observer.observe(ui, {childList: true, subtree: true});
      }
      return;
    }
    observer.observe(sidebar.parentElement, {childList: true});
    const tab = sidebar.querySelector("#viewOutline");
    const content = sidebar.querySelector("#sidebarContent");
    if (tab) observer.observe(tab, {attributes: true, attributeFilter: ["aria-selected"]});
    if (content && tab?.getAttribute("aria-selected") === "true") {
      // Keep the shortcut below the scrollable list, including for an empty outline.
      if (button.previousElementSibling !== content) content.after(button);
    } else {
      button.remove();
    }
  }
  function dispose() {
    shortcuts.delete(doc);
    observer.disconnect();
    views?.removeEventListener("load", onViewerLoad, true);
    for (const frame of views?.querySelectorAll(pdfFrames) || []) {
      frame.contentDocument?.getElementById("viewerContainer")?.removeEventListener("dblclick", openSidebar);
    }
    ui.removeEventListener("dblclick", closeSidebar);
    contextRoot?.removeEventListener("dblclick", closeContextPane);
    win.removeEventListener("pagehide", dispose);
    button.removeEventListener("click", launch);
    button.remove();
    style.remove();
  }
  doc.head.append(style);
  views?.addEventListener("load", onViewerLoad, true);
  views?.querySelectorAll(pdfFrames).forEach(bindViewer);
  ui.addEventListener("dblclick", closeSidebar);
  contextRoot?.addEventListener("dblclick", closeContextPane);
  button.addEventListener("click", launch);
  win.addEventListener("pagehide", dispose);
  shortcuts.set(doc, {button, dispose});
  syncButton(button);
  sync();
}

function onReaderToolbar({reader}) {
  try { addShortcut({reader, doc: reader._iframeWindow?.document}); }
  catch (e) { Zotero.logError(e); }
}

function startup({id, rootURI}) {
  packageURI = rootURI;
  if (!Zotero.isWin) return;
  for (const [key, target] of [["tools","main/menubar/tools"], ["file","main/library/item"]]) {
    const handle = Zotero.MenuManager.registerMenu({
      menuID: "toc-preview-" + key, pluginID: id, target,
      menus: [{
        menuType: "menuitem",
        onShowing(event, context) {
          context.menuElem?.setAttribute("label", "从目录页生成 PDF 书签…");
          if (key === "file") context.setVisible(startable(context.items));
          context.setEnabled(!running && startable(context.items));
        },
        onCommand(event, context) { return openPreview(context); }
      }]
    });
    if (handle) registrations.push(handle);
  }
  Zotero.Reader.registerEventListener("renderToolbar", onReaderToolbar, id);
  for (const reader of Zotero.Reader._readers || []) {
    onReaderToolbar({reader});
  }
}

function shutdown() {
  if (Zotero.isWin) Zotero.Reader.unregisterEventListener("renderToolbar", onReaderToolbar);
  for (const {dispose} of shortcuts.values()) {
    try { dispose(); } catch (e) { Zotero.logError(e); }
  }
  for (const id of registrations) Zotero.MenuManager.unregisterMenu(id);
  registrations.length = 0;
}
function install() {}
function uninstall() {}
