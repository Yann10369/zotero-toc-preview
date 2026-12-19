"""The installed XPI doubles as a Python zip application (isolated mode)."""
import sys
from pathlib import Path

def main():
    import tkinter as tk
    from tkinter import messagebox
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
    root=tk.Tk()
    root.withdraw()
    try:
        from preview import Preview
        if len(sys.argv)!=3 or sys.argv[2] not in ('edit','copy'):
            raise ValueError('请在 Zotero 里选中 PDF，使用工具菜单打开。')
        book=Path(sys.argv[1])
        if not book.is_absolute() or not book.is_file() or book.suffix.lower()!='.pdf':
            raise ValueError('未找到本机 PDF 文件。')
        Preview(root,book,sys.argv[2]=='edit')
        root.deiconify()
        root.lift()
        root.mainloop()
    except Exception as exc:
        messagebox.showerror('书页 · 无法启动',str(exc)+'\n请检查本机运行库和 PDF 文件是否可用。',parent=root)
        root.destroy()

if __name__=='__main__': main()
