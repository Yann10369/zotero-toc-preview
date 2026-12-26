import queue,threading,copy
from pathlib import Path
from concurrent.futures import CancelledError
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk
import engine as e

BG='#f4f6f8'
INK='#182b38'
MUTED='#546875'
ACCENT='#006a62'
FONT='Microsoft YaHei UI'

class Preview:
    def __init__(self,root,path,editable):
        self.root=root
        self.path=path
        self.editable=editable
        self.active=None
        self.entries=[]
        self.history=[]
        self.busy=''
        self.cache=None
        self.token=threading.Event()
        self.messages=queue.Queue()
        self.pending=None
        self.version=(path.stat().st_mtime_ns,path.stat().st_size)
        self.total,self.native,start,end,p1=e.inspect_book(path)
        self.first=tk.StringVar(value=str(start))
        self.last=tk.StringVar(value=str(end))
        self.anchor=tk.StringVar(value=str(p1))
        self.lang=tk.StringVar(value='简体中文')
        self.which=tk.StringVar(value='目录原图')
        self.only=tk.BooleanVar()
        self.head=tk.StringVar()
        self.level=tk.StringVar(value='1')
        self.printed=tk.StringVar()
        self.summary=tk.StringVar(value='书签')
        self.detail=tk.StringVar()
        self.status=tk.StringVar()
        self.page=start
        self.dirty=False
        self.build()
        self.buttons()
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(120,self.draw)
        root.after(90,self.poll)
        root.bind('<Control-z>',lambda event:self.undo())

    def build(self):
        w=self.root
        sw,sh=w.winfo_screenwidth(),w.winfo_screenheight()
        density=max(1,min(w.winfo_fpixels('1i')/96,sw/1120,sh/780,2.2))
        w.tk.call('tk','scaling',density*96/72)
        width,height=min(int(1160*density),sw-55),min(int(790*density),sh-102)
        w.geometry(f'{width}x{height}+{(sw-width)//2}+{max(15,(sh-height)//2-20)}')
        w.minsize(min(width,int(965*density)),min(height,int(580*density)))
        w.title('目录识别  ·  '+self.path.name)
        w.configure(bg=BG)
        style=ttk.Style(w)
        style.theme_use('clam')
        style.configure('.',font=(FONT,10),background=BG,foreground=INK)
        style.configure('TButton',padding=(10,6),background='#e5edf0',borderwidth=0)
        style.map('TButton',background=[('active','#d3e3e5')],foreground=[('disabled','#95a3a9')])
        style.configure('Accent.TButton',background=ACCENT,foreground='white')
        style.map('Accent.TButton',background=[('disabled','#c7d4d8'),('active','#00544f')],foreground=[('disabled','#f7fafb')])
        style.configure('Treeview',rowheight=max(29,int(w.winfo_fpixels('1i')*.29)),foreground=INK,
                        background='white',fieldbackground='white',font=(FONT,10),borderwidth=0)
        style.configure('Treeview.Heading',font=(FONT,9,'bold'),foreground=MUTED,background='#eaf0f4',padding=(2,6))
        style.map('Treeview',background=[('selected','#ccebe6')],foreground=[('selected','#003d39')])
        style.configure('Heading.TLabel',font=(FONT,10,'bold'))
        style.configure('Mode.Toolbutton',font=(FONT,10),padding=(9,5),borderwidth=0,
                        background='#e5edf0',foreground=MUTED)
        style.map('Mode.Toolbutton',background=[('selected','#ccebe6'),('active','#d3e3e5')],
                  foreground=[('disabled','#95a3a9'),('selected','#004a45')])
        def line(parent=w,**kw):
            f=ttk.Frame(parent)
            f.pack(fill='x',**kw)
            return f
        def button(parent,name,fn,accent=False,side='left'):
            b=ttk.Button(parent,text=name,width=0,command=fn,style='Accent.TButton' if accent else 'TButton')
            b.pack(side=side,padx=3)
            return b
        def field(frame,label,var,size):
            ttk.Label(frame,text=label).pack(side='left',padx=(0,5))
            inp=ttk.Entry(frame,textvariable=var,width=size,font=(FONT,10))
            inp.pack(side='left',padx=(0,10),ipady=3)
            return inp
        bar=line(padx=18,pady=(15,10))
        self.inputs=[field(bar,'目录页',self.first,5),field(bar,'至',self.last,5),
                     field(bar,'正文第 1 页 → PDF 页',self.anchor,5)]
        lang=ttk.Combobox(bar,textvariable=self.lang,values=['简体中文','英语'],state='readonly',width=9)
        lang.pack(side='left',padx=4,ipady=2)
        self.language=lang
        self.doScan=button(bar,'识别目录',self.scan,True,side='right')
        self.inputs[0].bind('<Return>',lambda ev:self.browse(0))
        self.inputs[2].bind('<Return>',lambda ev:self.refresh())
        self.inputs[2].bind('<FocusOut>',lambda ev:self.refresh() if self.entries else None)
        bottom=line(padx=15,pady=(4,13),side='bottom')
        self.applybook=button(bottom,'更新原件',lambda:self.write(False),True,side='right')
        self.copybook=button(bottom,'另存副本…',lambda:self.write(True),side='right')
        ttk.Label(bottom,textvariable=self.status).pack(side='left',padx=3)
        panes=ttk.Panedwindow(w,orient='horizontal')
        panes.pack(fill='both',expand=True,padx=18,pady=(6,9))
        left=ttk.Frame(panes,padding=(0,0,8,0))
        right=ttk.Frame(panes,padding=(8,0,0,0))
        panes.add(left,weight=6)
        panes.add(right,weight=5)
        bar=line(left,pady=(0,8))
        ttk.Label(bar,textvariable=self.summary,style='Heading.TLabel').pack(side='left')
        self.filter=ttk.Checkbutton(bar,text='仅看待核对',variable=self.only,command=self.refresh,
                                    style='Mode.Toolbutton')
        self.filter.pack(side='right')
        leftbar=bar
        form=line(left,side='bottom',pady=(7,1))
        self.undoButton=button(form,'撤销',self.undo)
        self.addButton=button(form,'插入',self.add)
        self.removeButton=button(form,'删除',self.remove)
        self.editButton=button(form,'确认本行',self.edit,True,side='right')
        form=line(left,side='bottom',pady=(8,0))
        self.depthField=field(form,'级别',self.level,2)
        self.pageField=field(form,'书页',self.printed,4)
        self.nameField=ttk.Entry(form,textvariable=self.head,font=(FONT,10))
        self.nameField.pack(fill='x',expand=True,side='left',ipady=3)
        for box in (self.depthField,self.pageField,self.nameField):box.bind('<Return>',self.edit)
        treebox=ttk.Frame(left)
        treebox.pack(fill='both',expand=True)
        tree=ttk.Treeview(treebox,columns=('title','page','to','check'),show='headings',selectmode='browse',height=9)
        self.tree=tree
        for key,title,width0 in [('title','标题',280),('page','书页',53),('to','PDF 页',65),('check','状态',101)]:
            tree.heading(key,text=title,anchor='w' if key=='title' else 'center')
            tree.column(key,width=int(width0*density),minwidth=40,stretch=key=='title',anchor='w' if key=='title' else 'center')
        scroll=ttk.Scrollbar(treebox,orient='vertical',command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        tree.pack(fill='both',expand=True)
        tree.tag_configure('warn',foreground='#97500b',background='#fff6e6')
        tree.tag_configure('error',foreground='#a52c1a',background='#ffedeb')
        tree.tag_configure('root',font=(FONT,10,'bold'))
        tree.bind('<<TreeviewSelect>>',self.select)
        tree.bind('<Double-1>',lambda ev:self.nameField.focus_set())
        tree.bind('<Delete>',self.remove)
        self.empty=ttk.Label(treebox,text='无待核对项',foreground=MUTED,background='white')
        bar=line(right,pady=(0,8))
        self.modes=[]
        for val in ['目录原图','跳转预览']:
            mode=ttk.Radiobutton(bar,text=val,variable=self.which,value=val,command=self.draw,
                                 style='Mode.Toolbutton')
            mode.pack(side='left',padx=(0,1))
            self.modes.append(mode)
        self.next=button(bar,'下一页',lambda:self.browse(1),side='right')
        ttk.Label(bar,textvariable=self.detail).pack(side='right',padx=6)
        self.prev=button(bar,'上一页',lambda:self.browse(-1),side='right')
        w.update_idletasks()
        leftbar.configure(height=bar.winfo_reqheight())
        leftbar.pack_propagate(False)
        self.canvas=tk.Canvas(right,bg='#dfe6ea',highlightthickness=0,width=int(380*density),height=280)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.redraw)
    def redraw(self,*args):
        if self.pending:self.root.after_cancel(self.pending)
        self.pending=self.root.after(120,self.draw)

    def delta(self):
        try:return int(self.anchor.get())-1
        except ValueError:return 0

    def browse(self,delta):
        self.which.set('目录原图')
        try:self.page=max(1,min(self.total,self.page+delta if delta else int(self.first.get())))
        except ValueError:return
        self.draw(True)

    def draw(self,manual=False):
        if self.busy:return
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if w<12 or h<12:return
        v=self.entries[self.active] if self.active is not None and self.active<len(self.entries) and not manual else None
        target=self.which.get()=='跳转预览'
        num=(e.destination(v,self.delta()) if target else v.source) if v else self.page
        if not 1<=num<=self.total or (target and v and v.page<1):
            self.canvas.delete('all');self.detail.set('页码无效');return
        self.page=num
        try:
            if not self.cache or self.cache[0]!=num:
                with e.pdf.PdfDocument(self.path) as d:self.cache=num,e.render(d,num,1870)
            page=self.cache[1]
            show_row=bool(v and v.y and not target)
            extra=min(int(h*.22),95) if show_row else 0
            ratio=min((w-12)/page.width,(h-14-extra)/page.height)
            sw,sh=max(1,int(page.width*ratio)),max(1,int(page.height*ratio))
            image=page.resize((sw,sh),Image.Resampling.LANCZOS).convert('RGB')
            self.canvas.delete('all')
            self.preview=ImageTk.PhotoImage(image)
            x0=(w-sw)//2
            self.canvas.create_image(x0,6,anchor='nw',image=self.preview)
            if show_row:
                y=int(v.y*sh)+6
                self.canvas.create_rectangle(x0+5,y-max(5,sh*.011),x0+sw-5,y+max(5,sh*.011),outline=ACCENT,width=2)
                yc=int(v.y*page.height)
                part=page.crop((int(page.width*.075),yc-27,int(page.width*.94),yc+27))
                self.strip=ImageTk.PhotoImage(part.resize((w-12,max(1,min(extra-4,int((w-12)*part.height/part.width)))),Image.Resampling.LANCZOS))
                self.canvas.create_image(w//2,h-extra//2,image=self.strip)
            self.detail.set(f'{num} / {self.total}')
        except Exception as exc:
            self.canvas.delete('all')
            self.detail.set('预览失败')
            self.status.set(str(exc)[:65])

    def buttons(self):
        active=self.active is not None and not self.busy
        def enable(b,v):b.configure(state='normal' if v else 'disabled')
        for b in (*self.inputs,self.prev,self.next,self.modes[0]):enable(b,not self.busy)
        enable(self.filter,self.entries and not self.busy)
        enable(self.modes[1],active)
        self.language.configure(state='disabled' if self.busy else 'readonly')
        self.doScan.configure(text='取消识别' if self.busy=='scan' else '识别目录')
        enable(self.doScan,self.busy!='write')
        for b in (self.editButton,self.removeButton,self.nameField,self.depthField,self.pageField):enable(b,active)
        enable(self.addButton,hasattr(self,'stamp') and not self.busy)
        enable(self.undoButton,self.history and not self.busy)
        enable(self.copybook,self.entries and not self.busy)
        enable(self.applybook,self.editable and self.entries and not self.busy)

    def reset_editor(self):
        self.active=None
        self.head.set('');self.level.set('1');self.printed.set('')

    def refresh(self,prefer=None):
        if self.busy:return
        self.status.set('')
        self.tree.delete(*self.tree.get_children())
        issues=e.problems(self.entries,self.total,self.delta())
        warn=0
        old=self.active
        self.reset_editor()
        for i,v in enumerate(self.entries):
            num=e.destination(v,self.delta())
            state=issues.get(i,v.note)
            if state:warn+=1
            if self.only.get() and not state:continue
            style='error' if i in issues else 'warn' if state else 'root' if v.level==1 else 'normal'
            self.tree.insert('','end',iid=str(i),values=('　'*(v.level-1)+v.title,v.page or '—',num if v.page else '—',state),tags=(style,))
        self.summary.set(f'书签  {len(self.entries)}' if self.entries else '书签')
        self.filter.configure(text=f'仅看待核对 ({warn})' if self.entries else '仅看待核对')
        visible=self.tree.get_children()
        if visible:
            self.empty.place_forget()
            index=prefer if prefer is not None else old or 0
            iid=next((key for key in visible if int(key)>=index),visible[-1])
            self.tree.selection_set(iid);self.tree.focus(iid);self.tree.see(iid)
            self.select()
        else:
            self.which.set('目录原图')
            if self.entries:
                self.empty.place(relx=.5,rely=.48,anchor='center')
            else:
                self.empty.place_forget()
            self.redraw()
        self.buttons()

    def select(self,*args):
        selected=self.tree.selection()
        if not selected or self.busy:return
        i=int(selected[0])
        if self.active==i:return
        self.active=i
        v=self.entries[i]
        self.head.set(v.title);self.printed.set(str(v.page or ''));self.level.set(str(v.level))
        self.buttons()
        self.redraw()

    def remember(self):
        self.history.append((copy.deepcopy(self.entries),self.active or 0))
        self.history=self.history[-25:]
        self.dirty=True

    def undo(self):
        if self.history and not self.busy:
            self.entries,i=self.history.pop();self.only.set(False);self.refresh(i)

    def edit(self,*ev):
        if self.active is None or self.busy:return
        try:
            level=int(self.level.get());num=int(self.printed.get())
            assert 1<=level<=6 and num>0 and self.head.get().strip()
        except (ValueError,AssertionError):
            self.status.set('请检查级别（1–6）、书页和标题。');return
        self.remember()
        i=self.active;v=self.entries[i]
        v.level=level;v.title=self.head.get().strip();v.page=num;v.note=''
        self.refresh(i+1)

    def add(self):
        if self.busy:return
        self.remember()
        i=self.active
        v=self.entries[i] if i is not None else e.Entry(1,'',1)
        pos=i+1 if i is not None else len(self.entries)
        self.entries.insert(pos,e.Entry(v.level,'',v.page,v.source,v.y,'新建'))
        self.refresh(pos)
        self.nameField.focus_set()

    def remove(self,*ev):
        if self.active is None or self.busy:return
        self.remember()
        i=self.active;self.entries.pop(i);self.refresh(i)

    def launch(self,operation,fn):
        self.busy=operation;self.buttons()
        self.token.clear()
        def run():
            try:self.messages.put(('ok',fn()))
            except CancelledError:self.messages.put(('cancel',None))
            except Exception as exc:self.messages.put(('error',str(exc)))
        threading.Thread(target=run,daemon=False).start()

    def scan(self):
        if self.busy=='scan':
            self.token.set();self.status.set('正在取消…');return
        if self.busy:return
        try:
            a,b,p=[int(v.get()) for v in (self.first,self.last,self.anchor)]
            if not (1<=a<=b<=self.total and 1<=b-a+1<=24):raise ValueError()
            if not 1<=p<=self.total:
                self.status.set('正文起始页超出范围。');return
        except ValueError:
            self.status.set('请检查页码范围，每次可识别 1 至 24 页。');return
        if self.dirty and not messagebox.askyesno('重新识别','识别成功后将替换当前编辑内容，继续吗？',parent=self.root):return
        lang='en-US' if self.lang.get()=='英语' else 'zh-Hans-CN'
        self.status.set('准备目录页…')
        def task():
            if self.version!=(self.path.stat().st_mtime_ns,self.path.stat().st_size):
                raise ValueError('PDF 已更新，请重新打开插件。')
            stamp=e.fingerprint(self.path)
            return stamp,e.scan(self.path,a,b,p-1,self.native,lang,lambda s:self.messages.put(('info',s)),self.token)
        self.launch('scan',task)

    def poll(self):
        while not self.messages.empty():
            kind,result=self.messages.get()
            if kind=='info':
                self.status.set(result);continue
            op=self.busy
            self.busy=''
            self.buttons()
            if kind=='cancel' or op=='scan' and self.token.is_set():
                self.status.set('')
            elif kind=='error':
                self.status.set('')
                messagebox.showerror('目录识别',result,parent=self.root)
            elif op=='scan':
                self.stamp,(self.entries,offset,_)=result
                self.history.clear();self.dirty=False
                self.only.set(False);self.anchor.set(str(offset+1))
                self.which.set('目录原图')
                self.refresh(0)
            else:
                self.dirty=False
                if self.overwrite and result is not None:
                    messagebox.showwarning('书签已保存，备份未清理',
                        f'原件已通过校验。临时备份被占用或有变动，请检查以下文件。\n\n{result}',parent=self.root)
                else:
                    saved=('原件已更新，书签校验通过。' if self.overwrite else '副本已保存\n\n'+str(result))
                    messagebox.showinfo('保存完成',saved,parent=self.root)
                if self.overwrite:self.root.destroy();return
                self.status.set('')
        self.root.after(90,self.poll)

    def write(self,as_copy):
        if self.busy or not self.entries or (not self.editable and not as_copy):return
        if self.active is not None:
            v=self.entries[self.active]
            if (self.head.get(),self.level.get(),self.printed.get())!=(v.title,str(v.level),str(v.page or '')):
                self.status.set('请先确认本行。');return
        try:
            delta=int(self.anchor.get())-1
            if not 0<=delta<self.total:raise ValueError()
        except ValueError:self.status.set('请填写正确的正文起始位置。');return
        if not hasattr(self,'stamp'):
            self.status.set('请先识别目录。');return
        rows=e.keep_margins(self.entries,self.native,delta)
        issues=e.problems(rows,self.total,delta)
        if issues:
            self.only.set(False)
            first=next(iter(issues))
            self.refresh(next((i for i,v in enumerate(self.entries) if v is rows[first]),0))
            self.status.set(issues[first]);return
        dest=None
        if as_copy:
            name=filedialog.asksaveasfilename(parent=self.root,title='另存为新的 PDF 文件',defaultextension='.pdf',
                initialdir=str(self.path.parent),initialfile=self.path.stem+'（多级书签）.pdf',filetypes=[('PDF','*.pdf')])
            if not name:return
            dest=Path(name)
            if dest.exists():self.status.set('请使用新文件名，已有文件不会被覆盖。');return
        left=sum(bool(v.note) for v in self.entries)
        text=('另存副本，保留原件？' if as_copy else '更新原件并替换原有书签？')
        text+=f'\n书签  {len(self.native)} → {len(rows)}'
        if left:text+=f'　待核对  {left}'
        if not as_copy:text+='\n原有层级和精确位置可能丢失。校验成功后自动删除临时备份。'
        text+='\n\n'+str(dest or self.path)
        if not messagebox.askokcancel('确认保存书签',text,parent=self.root,default='cancel'):return
        self.overwrite=not as_copy
        self.status.set('正在保存并校验…')
        self.launch('write',lambda:e.save(self.path,rows,self.total,delta,self.stamp,dest))

    def close(self):
        if self.busy=='write':
            self.status.set('正在校验文件，请稍候。');return
        if self.dirty and not messagebox.askyesno('关闭','关闭将放弃未保存的更改。继续吗？',parent=self.root):return
        self.token.set();self.root.destroy()
