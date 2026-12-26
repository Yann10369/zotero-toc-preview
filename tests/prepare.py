"""Prepare an isolated, offline Zotero profile for the shortcut smoke test."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZipFile
from pypdf import PdfWriter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build import build
from contextlib import redirect_stdout


def prepare():
    with redirect_stdout(sys.stderr):
        package = build()
    profile = Path(tempfile.mkdtemp(prefix="ztoc-shortcut-"))
    data = profile / "test-library"
    extensions = profile / "extensions"
    data.mkdir()
    extensions.mkdir()
    prefs = {
        "extensions.zotero.useDataDir": True,
        "extensions.zotero.dataDir": str(data),
        "extensions.zotero.firstRun2": False,
        "extensions.zotero.firstRunGuidance": False,
        "extensions.zotero.automaticScraperUpdates": False,
        "extensions.zotero.triggerProxyAuthentication": False,
        "extensions.zotero.sync.autoSync": False,
        "extensions.zotero.httpServer.enabled": False,
        "extensions.zoteroWinWordIntegration.skipInstallation": True,
        "extensions.zoteroOpenOfficeIntegration.skipInstallation": True,
        "extensions.autoDisableScopes": 0,
        "extensions.startupScanScopes": 1,
        "extensions.enabledScopes": 1,
        "extensions.update.enabled": False,
        "extensions.systemAddon.update.enabled": False,
        "extensions.zotero.tocOCR.pythonw": str(Path(sys.executable).with_name("pythonw.exe")),
        "app.update.auto": False,
        "network.proxy.type": 1,
        "network.proxy.http": "127.0.0.1",
        "network.proxy.http_port": 1,
        "network.proxy.ssl": "127.0.0.1",
        "network.proxy.ssl_port": 1,
        "intl.locale.requested": "zh-CN",
    }
    (profile / "user.js").write_text("".join(
        f'user_pref("{k}", {json.dumps(v)});\n' for k, v in prefs.items()
    ), encoding="utf8")
    for name in ("empty", "book"):
        pdf = PdfWriter()
        for i in range(90 if name == "book" else 10):
            pdf.add_blank_page(420, 595)
            if name == "book":
                chapter = pdf.add_outline_item("第 %d 章  章节示例" % (i+1), i)
                if i == 0:
                    pdf.add_outline_item("1.1 示例", 0, parent=chapter)
        pdf.write(profile / (name + ".pdf"))
        pdf.close()
    with ZipFile(package) as z:
        app = json.loads(z.read("manifest.json"))["applications"]["zotero"]
    shutil.copyfile(package, extensions / (app["id"] + ".xpi"))
    runner = dict(app, id="ztoc-test@local.zotero", update_url="https://example.invalid/updates.json")
    with ZipFile(extensions / (runner["id"] + ".xpi"), "w") as test:
        test.writestr("manifest.json", json.dumps({
            "manifest_version": 2, "name": "Isolated sidebar test", "version": "1.0",
            "applications": {"zotero": runner},
        }))
        test.write(ROOT / "tests" / "shortcut.js", "bootstrap.js")
    return profile


if __name__ == "__main__":
    print(prepare())
