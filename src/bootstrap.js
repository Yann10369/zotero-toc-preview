/* global Zotero, Services, Components, PathUtils, IOUtils */
var registrations = [];
var running = false;
var packageURI;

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

async function openPreview(context) {
  const win = Zotero.getMainWindow();
  if (running) return;
  running = true;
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
      const reader = context.tabID && Zotero.Reader.getByTabID(context.tabID);
      if (reader?.itemID === item.id && reader.reload) {
        try { await reader.reload(); } catch (e) { Zotero.logError(e); }
      }
    }
  } catch (e) {
    Zotero.logError(e);
    win.alert("书页 · 目录识别\n\n" + (e.message || String(e)));
  } finally {
    running = false;
  }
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
}

function shutdown() {
  for (const id of registrations) Zotero.MenuManager.unregisterMenu(id);
  registrations.length = 0;
}
function install() {}
function uninstall() {}
