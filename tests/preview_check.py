"""Exercise the packaged preview in a hidden Tk window with a generated PDF."""
import ctypes
import os
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build import build
package = build()
sys.path.insert(0, str(package))
sys.argv[0] = str(package)
import preview
import engine
sys.path.insert(0, str(ROOT / "tests"))
from test_windows_ocr import make_pdf, CN

ctypes.windll.user32.SetProcessDPIAware()
root = tk.Tk()
root.withdraw()
root.attributes("-alpha", 0)
if os.getenv("TOC_TEST_DPI"):
    root.winfo_fpixels = lambda _: float(os.environ["TOC_TEST_DPI"])
errors = []
root.report_callback_exception = lambda t, v, tb: errors.append(str(v))
output = Path(tempfile.mkdtemp(prefix="ztoc-preview-"))
print(output, flush=True)

def settle(wait=0.25):
    until = time.monotonic()+wait
    while time.monotonic() < until:
        root.update()
        time.sleep(.01)
    assert not errors, errors

def capture(name):
    settle()
    assert ui.tree.winfo_rooty() == ui.canvas.winfo_rooty()
    for control in [ui.next, ui.prev, *ui.modes, ui.doScan, ui.filter, ui.applybook, ui.copybook]:
        assert control.winfo_ismapped() and control.winfo_width()>=control.winfo_reqwidth(), control
    ImageGrab.grab(window=root.winfo_id()).save(output / (name+".png"))

with tempfile.TemporaryDirectory() as temp, patch.object(preview.messagebox, "showerror",
        side_effect=lambda title,text,**kw: errors.append(text)):
    book,delta = make_pdf(Path(temp), CN, "simsun.ttc")
    before = engine.fingerprint(book)
    ui = preview.Preview(root, book, True)
    root.deiconify()
    capture("empty")
    assert not ui.status.get() and not ui.entries and ui.detail.get()=="2 / 14"
    ui.doScan.invoke()
    for _ in range(150):
        settle(.1)
        if not ui.busy: break
    assert len(ui.entries)==len(CN) and ui.active==0 and not ui.status.get()
    assert [row.page for row in ui.entries]==[row[2] for row in CN]
    capture("recognized")
    ui.modes[1].invoke()
    assert ui.detail.get()=="3 / 14"
    ui.modes[0].invoke()
    ui.head.set("校对标题")
    ui.editButton.invoke()
    assert ui.entries[0].title=="校对标题" and not ui.status.get()
    ui.undoButton.invoke()
    assert ui.entries[0].title!="校对标题"
    for row in ui.entries: row.note=""
    ui.filter.invoke()
    assert not ui.tree.get_children() and ui.which.get()=="目录原图"
    ui.filter.invoke()
    root.geometry("%dx%d" % root.minsize())
    ui.total = 1485
    capture("compact")
    ui.total = 14
    ui.pageField.delete(0,"end")
    ui.editButton.invoke()
    assert ui.status.get()
    ui.printed.set("1")
    ui.editButton.invoke()
    assert not ui.status.get()
    with patch.object(preview.messagebox,"askokcancel",return_value=False) as ask:
        ui.applybook.invoke()
        assert ask.called and "替换原有书签" in ask.call_args.args[1]
    assert engine.fingerprint(book)==before
    root.destroy()
print("PASS packaged preview, OCR, navigation, edit, undo, filter, validation and cancel")
