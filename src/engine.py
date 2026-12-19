"""Local OCR for single-column printed tables of contents. Page numbers are 1-based."""
import os, sys, subprocess, time, tempfile, re, shutil, hashlib, zipfile, unicodedata
from pathlib import Path
from collections import Counter
from dataclasses import dataclass
from concurrent.futures import CancelledError
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdf
from pypdf import PdfReader

@dataclass
class Entry:
    level: int
    title: str
    page: int
    source: int = 0
    y: float = 0
    note: str = ''
    original: bool = False

def resource(name):
    package = Path(sys.argv[0])
    if package.suffix.lower() == '.xpi':
        with zipfile.ZipFile(package) as z:
            return z.read(name).decode('utf-8')
    return Path(__file__).with_name(name).read_text(encoding='utf-8')

def render(doc, page_no, edge):
    page = doc[page_no-1]
    try:
        bmp = page.render(scale=edge / max(page.get_size()), grayscale=True)
        try:
            return bmp.to_pil().copy()
        finally:
            bmp.close()
    finally:
        page.close()

def ranges(vector, gap):
    found = np.flatnonzero(vector)
    for group in np.split(found, np.where(np.diff(found) > gap+1)[0]+1):
        if group.size:
            yield int(group[0]), int(group[-1]+1)

def prepare(im, folder, idx):
    # Leave white space between rows and isolate the right-hand page column.
    w,h = im.size
    pixels = np.asarray(im) < 158
    ink = pixels[:, int(w*.045):int(w*.95)]
    bands = [(a,b) for a,b in ranges(ink.sum(1) >= max(3, round(w*.003)), 2)
             if 9 <= b-a < 100 and a > h*.025 and b < h*.969]
    if not bands:
        return []
    median = np.median([b-a for a,b in bands])
    lines = []
    for a,b in bands:
        if b-a < median*.54: continue
        block = pixels[a:b].copy()
        block[:,:int(w*.045)] = False
        block[:,int(w*.963):] = False
        # Group nearby glyphs, omitting the dotted leaders.
        # Isolate full-height digit clusters even when leaders nearly touch them.
        strong = block.sum(0) >= max(3,int(median*.23))
        clusters = [(x,z) for x,z in ranges(strong,int(median*.8))
                    if z-x >= 2 and block[:,x:z].any(1).sum() >= median*.38]
        if not clusters or clusters[0][0] > w*.55: continue
        last,stop = clusters[-1]
        right = last > w*.65 and stop-last < median*4.7 and len(clusters)>1
        end = clusters[-2][1] if right else stop
        x = clusters[0][0]
        ab = (max(0,a-4),min(h,b+4))
        title = im.crop((max(0,x-6),ab[0],min(w,end+7),ab[1]))
        number = im.crop((max(0,last-int(median*.65)),ab[0],min(w,stop+int(median*.42)),ab[1])) if right else None
        lines.append((x/w,(a+b)/(2*h),title,number))
    if not lines: return []
    if len(lines)>150:
        raise ValueError('单页行数过多，请检查是否存在噪点、倾斜或复杂排版。')
    canvas = Image.new('L',(w+80,64*(len(lines)+2)),255)
    numbers = Image.new('L',(680,64*len(lines)),255)
    font = ImageFont.truetype(str(Path(os.environ['SystemRoot'])/'Fonts/times.ttf'),36)
    draw = ImageDraw.Draw(numbers)
    for i,(x,y,title,num) in enumerate(lines):
        h0 = 64*i+32
        canvas.paste(title,(38,h0+64-title.height//2))
        if num:
            draw.text((22,h0),'Printed page',fill=0,font=font,anchor='lm')
            draw.text((398,h0),'of the book',fill=0,font=font,anchor='lm')
            ni = np.asarray(num)<150
            rr = [(a,b) for a,b in ranges(ni.any(0),2) if ni[:,a:b].any(1).sum() > median*.35]
            if rr:
                xs,xe = rr[0][0],rr[-1][1]
                ys = np.where(ni[:,xs:xe].any(1))[0]
                num = num.crop((xs,int(ys[0]),xe,int(ys[-1])+1))
            f = min(25/num.height,148/num.width)
            scaled = num.resize((max(1,int(num.width*f)),max(1,int(num.height*f))),Image.Resampling.LANCZOS)
            numbers.paste(scaled,(230,h0-scaled.height//2))
            numbers.paste(scaled,(330,h0-scaled.height//2))
    canvas.save(folder/f'r{idx:03d}t.png')
    numbers.save(folder/f'r{idx:03d}p.png')
    return [(x,y,num is not None) for x,y,_,num in lines]

def recognize(folder,lang,notify,cancel):
    ps = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = resource('ocr.ps1')
    env = dict(os.environ,TOC_LANG=lang,TOC_WORK=str(folder))
    with subprocess.Popen([str(ps),'-NoLogo','-NonInteractive','-NoProfile','-Command',script],
                          cwd=str(folder),env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        started = time.monotonic()
        while True:
            try:
                stdout,err = proc.communicate(timeout=.25)
                break
            except subprocess.TimeoutExpired:
                if cancel.is_set() or time.monotonic()-started>150:
                    proc.kill()
                    if cancel.is_set(): raise CancelledError()
                    raise TimeoutError('识别超时，请缩短页码范围后重试。')
                notify('正在离线识别  ·  已完成 %d / %d 张' % (len(list(folder.glob('*.png.txt'))),len(list(folder.glob('*.png')))))
        if proc.returncode:
            raise RuntimeError('Windows OCR 不可用，请检查语言包和系统权限。\n'+err.decode('utf-8','replace')[:350])
        return stdout.decode('utf-8','replace').strip().splitlines()[-1:]

def wordrows(path, n):
    result = [[] for _ in range(n)]
    for ln in path.read_text(encoding='utf-8-sig').splitlines():
        x,y,w,h,t = ln.split(',',4)
        x,y,w,h = map(float,(x,y,w,h))
        i = int((y+h/2)//64)
        if 0<=i<n: result[i].append((x,w,unicodedata.normalize('NFKC',t)))
    return [sorted(r) for r in result]

def rawrows(folder,i,lines):
    if not lines:return []
    names = wordrows(folder/f'r{i:03d}t.png.txt',len(lines)+2)[1:-1]
    nums = wordrows(folder/f'r{i:03d}p.png.txt',len(lines))
    result=[]
    for (x,y,hasnum),words,nums0 in zip(lines,names,nums):
        name = ''.join(z for _,_,z in words).strip(' .、，,·…_。')
        def decode(low,high):
            val = ''.join(z for xx,ww,z in nums0 if low < xx+ww/2 < high)
            return re.sub(r'[^0-9]', '', val.translate(str.maketrans('oOilI]','001111')))
        number = decode(217,309) or decode(309,390)
        repeated = re.fullmatch(r'(\d{3,4})\1',number)
        if repeated: number=repeated[1]
        if not hasnum and (not name or name.lower() in ('目录','contents','目次','tableofcontents') or re.fullmatch('[IVXivx]+',name)): continue
        if not hasnum and x>.35: continue
        result.append((x,y,name,int(number or 0),words))
    return result

def normalized(text):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',text)).lower()

def existing(doc):
    result=[]
    for b in doc.get_toc():
        dest=b.get_dest()
        if dest:
            page=dest.get_index()
            if page is not None and 0<=page<len(doc):
                result.append(Entry(b.level+1,b.get_title(),page+1,original=True))
    return result

def inspect_book(path):
    with pdf.PdfDocument(path) as doc:
        total=len(doc)
        native=existing(doc)
    roots=[v for v in native if v.level==1]
    first=next((r.page for r in roots if normalized(r.title) in ('目录','目次','contents','tableofcontents')),min(4,total))
    end=next((r.page-1 for r in roots if r.page>first), min(total,first+4))
    start=next((r.page for r in roots if re.match(r'(?:第[一1]章|chapter\s*1\b|1[ .])',r.title,re.I)),min(total,end+1))
    return total,native,first,min(end,first+23),start

chapter_re=re.compile(r'^(第([0-9零〇一二三四五六七八九十百]+)[章节篇部卷]|附录[A-Za-z0-9一二三四五六七八九十]?|chapter\s*(\d+))',re.I)
def separate(words):
    for j in range(min(len(words)-1,8),0,-1):
        x=words[j][0]
        prev,width,_=words[j-1]
        if x>160:continue
        if x-prev-width>=10:
            start=''.join(v[2] for v in words[:j])
            if re.fullmatch(r'[0-9ilIL&凵巧土生」][\d.、,ilIL&凵巧」上这五主不x]{0,10}',start):
                return start,''.join(v[2] for v in words[j:]).strip(' .、，,·…_。')
    return None,None

def format_label(label):
    label=re.sub(r'(?<=[\u3400-\u9fff])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[\u3400-\u9fff])',' ',label)
    return label.strip()

def parse(sheets, native, offset, lang):
    result=[]
    major=minor=sub=0
    live=False
    for sheet,raw in sheets.items():
        # Estimate indentation separately for mirrored even and odd margins.
        chapter_x=[x for x,_,t,_,_ in raw if chapter_re.match(t)]
        xs=sorted(x for x,_,_,_,_ in raw if x<.4)
        centers=[]
        for x in xs:
            if not centers or x-np.mean(centers[-1])>.019: centers.append([])
            centers[-1].append(x)
        centers=[float(np.mean(c)) for c in centers if len(c)>1 or any(abs(c[0]-r)<.012 for r in chapter_x)]
        for x,y,text,num,words in raw:
            flags=[]
            if re.match(r'^第[0-9]+童',text):
                text=re.sub(r'^(第[0-9]+)童',r'\1章',text)
                flags.append('核对章节')
            english = lang.startswith('en') and bool(words)
            if english:
                spaced=' '.join(t for _,_,t in words).strip(' .')
                spaced=re.sub(r'\s*([.,])\s*(?=[\dIl])',r'\1',spaced)
                if re.match(r'(?i)^chapter [Il](?: |$)',spaced):
                    spaced=re.sub(r'(?i)^chapter [Il](?= |$)','Chapter 1',spaced)
                    text=spaced.replace(' ','')
                    flags.append('核对编号')
            ch=chapter_re.match(text)
            dep=1+min(range(len(centers)),key=lambda i:abs(x-centers[i])) if centers else 1
            if ch:
                level=1
                digits=ch[2] or ch[3] or ''
                major=int(digits) if digits.isdigit() else major+1
                minor=sub=0
                live=True
                title=ch[1]+' '+format_label(text[ch.end():])
            else:
                if live and len(centers)==2 and not chapter_x:dep+=1
                if live and dep==1 and not chapter_x and len(centers)==1:
                    dep=2
                pref,body=separate(words)
                if pref is None:
                    match=re.match(r'^([0-9Il]+(?:[.,、][0-9Il]+){1,5})\s*(.+)$',text)
                    if match:pref,body=match.groups()
                if pref and body:
                    norm=re.sub('[,、]','.',pref).translate(str.maketrans('lIL','111'))
                    dotted=re.fullmatch(r'\d+(?:\.\d+){0,5}',norm)
                    if dotted and norm.count('.')>=1 and (not live or norm.split('.')[0]==str(major)):
                        explicit=norm.count('.')+1
                        if explicit>3 or explicit==3 and dep==2 or explicit==2 and dep==3 and len(norm.split('.')[-1])==1 and len(centers)<3:
                            dep=explicit
                    if live and major and dep in (2,3) and len(centers)>=2:
                        guess=f'{major}.{minor+1}' if dep==2 else f'{major}.{minor}.{sub+1}'
                        if norm==guess or norm.replace('.','')==guess.replace('.',''):
                            norm=guess
                        elif dotted and len(norm.split('.'))==dep and norm.startswith(f'{major}.') and int(norm.split('.')[-1])<50:
                            flags.append('编号不连续')
                        else:
                            flags.append('推测编号')
                            norm=guess
                        level=dep
                        if dep==2:
                            minor=int(norm.split('.')[-1]);sub=0
                        else:sub=int(norm.split('.')[-1])
                    elif dotted:
                        level=norm.count('.')+1
                        if not live and level==1 and len(norm)>1:
                            level=dep
                            flags.append('核对编号')
                        if live and level==2:minor=int(norm.split('.')[-1]);sub=0
                        if live and level==3:sub=int(norm.split('.')[-1])
                    else:
                        flags.append('核对编号')
                        level=dep
                    if pref!=norm and norm.replace('.','')!=re.sub(r'[.,、]','',pref):
                        if '推测编号' not in flags:flags.append('核对编号')
                    title=norm+' '+format_label(body)
                else:
                    level=min(6,dep)
                    if text in ('」题','刂题','习題'):
                        text='习题';flags.append('核对标题')
                    if live and re.match(r'^(习题|本章|复习题|思考题|小结|参考文献|练习)',text):
                        level=2
                    title=format_label(text)
                    if lang.startswith('en') and words:
                        title=' '.join(t for _,_,t in words).strip(' .')
            if english:
                if ch or not pref or not body:title=spaced
                elif title.split(' ',1)[0] and ' ' in spaced:
                    title=title.split(' ',1)[0]+' '+spaced.split(' ',1)[1]
            if not title.strip() or re.search(r'[°^|�]|[a-zA-Z]{2}[,、]|\d[Oo]{2}|[A-Z]{2}[a-z][A-Z]',title):flags.append('核对标题')
            result.append(Entry(min(6,level),title.strip(),num,sheet,y,' · '.join(flags)))
    anchors={normalized(v.title):v.page for v in native if v.level==1}
    votes=[anchors[normalized(v.title)]-v.page for v in result
           if v.level==1 and v.page and normalized(v.title) in anchors]
    guess=Counter(votes).most_common(1)
    if guess and guess[0][1]>=2 and guess[0][1]>len(votes)/2:
        offset=guess[0][0]
    for i,v in enumerate(result):
        if v.page:continue
        if normalized(v.title) in anchors:
            v.page=anchors[normalized(v.title)]-offset
            v.note='原书签页码'
        elif i and i+1<len(result) and result[i-1].page==result[i+1].page and result[i-1].page:
            v.page=result[i-1].page
            v.note='推测页码'
        elif i and result[i-1].page==1 and i+1<len(result) and 1<result[i+1].page<=3:
            v.page=1
            v.note='推测页码'
        else:v.note='缺少页码'
    return result,offset,votes.count(offset)

def scan(path,start,end,offset,native,lang,notify,cancel):
    if cancel.is_set():raise CancelledError()
    if not 1<=end-start+1<=24:raise ValueError('每次请选择 1 至 24 页目录。')
    with tempfile.TemporaryDirectory(prefix='zotero-toc-') as temp:
        folder=Path(temp)
        with pdf.PdfDocument(path) as d:
            if not 1<=start<=end<=len(d):raise ValueError('目录页超出 PDF 范围。')
            pages={}
            for i in range(start,end+1):
                if cancel.is_set():raise CancelledError()
                notify('提取目录  ·  PDF 第 %d 页'%i)
                pages[i]=prepare(render(d,i,1870),folder,i)
        if not any(pages.values()):raise ValueError('没有找到目录行，请检查目录页范围。')
        recognize(folder,lang,notify,cancel)
        if cancel.is_set():raise CancelledError()
        raw={n:rawrows(folder,n,lines) for n,lines in pages.items()}
        rows,delta,votes=parse(raw,native,offset,lang)
        if not rows or not any(v.page and v.title for v in rows):raise ValueError('未识别到带页码的目录，请检查所选页和 Windows OCR 语言。')
        return rows,delta,votes

def destination(row,delta):
    return row.page if row.original else row.page+delta

def problems(rows,total,delta):
    last_depth=0
    last_page=0
    issues={}
    for i,row in enumerate(rows):
        number=destination(row,delta)
        if not row.title.strip() or any(ord(c)<32 for c in row.title):
            issues[i]='标题为空或含控制字符'
        elif not (row.page>=1 and 1<=number<=total):issues[i]='页码为空或越界'
        elif not 1<=row.level<=min(6,last_depth+1):issues[i]='层级跳跃'
        elif number<last_page:issues[i]='页码倒退'
        last_depth=row.level
        last_page=number
    return issues

def keep_margins(rows,native,delta):
    pages=[destination(v,delta) for v in rows if v.page>0]
    if not pages:return rows
    first,last=min(pages),max(pages)
    return [v for v in native if v.page<first and v.level==1]+rows+[v for v in native if v.page>last and v.level==1]

def fingerprint(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for piece in iter(lambda:f.read(1024*1024),b''):h.update(piece)
        return h.digest()

def checked_copy(src, target):
    with src.open('rb') as f, target.open('xb') as out:
        try:
            shutil.copyfileobj(f,out,1024*1024)
            out.flush()
            os.fsync(out.fileno())
        except Exception:
            out.close()
            target.unlink(missing_ok=True)
            raise

def verify(path,total,planned):
    with pdf.PdfDocument(path) as doc:
        if len(doc)!=total:raise ValueError('PDF 总页数不一致。')
        observed=[(v.level,v.title,v.page) for v in existing(doc)]
        if observed!=planned:raise ValueError('回读的书签标题、层级或目标页与预览不一致。')

def save(path,rows,total,delta,initial,copy_to=None):
    """Return the copy path for Save As, or a retained backup path on cleanup failure.

    An in-place update returns None after successful verification and cleanup.
    """
    if not rows or problems(rows,total,delta):raise ValueError('请先修正标题、层级和页码。')
    if not copy_to and (path.is_symlink() or path.stat().st_nlink!=1):
        raise ValueError('此文件为链接或有多个硬链接，请另存副本。')
    if fingerprint(path)!=initial:raise ValueError('PDF 已被其他程序修改，请重新打开。')
    planned=[(v.level,v.title,destination(v,delta)) for v in rows]
    folder=copy_to.parent if copy_to else path.parent
    with tempfile.TemporaryDirectory(prefix='.toc-',dir=folder) as tmp:
        staged=Path(tmp)/'book.pdf'
        with path.open('rb') as f:
            reader=PdfReader(f)
            if reader.is_encrypted or '/Perms' in reader.root_object or '/AcroForm' in reader.root_object:
                raise ValueError('暂不处理加密、带签名或表单的 PDF。')
            if total!=len(reader.pages):raise ValueError('PDF 页数发生了变化。')
            if not reader._startxref:raise ValueError('原 PDF 索引不完整，无法安全增量保存。')
            write_increment(reader,planned,staged)
        with staged.open('rb') as f, path.open('rb') as src:
            for chunk in iter(lambda:src.read(1024*1024),b''):
                if f.read(len(chunk))!=chunk:raise ValueError('原始 PDF 数据校验失败。')
        verify(staged,total,planned)
        if fingerprint(path)!=initial:raise ValueError('PDF 在保存期间发生变化。')
        if copy_to:
            if copy_to.suffix.lower()!='.pdf':raise ValueError('请使用 .pdf 扩展名。')
            # On Windows rename is atomic and fails if the destination exists.
            if copy_to.exists():raise FileExistsError('此文件已存在，请选用新文件名。')
            os.rename(staged,copy_to)
            return copy_to
        from datetime import datetime
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        backup=path.with_name(path.stem+'（书签备份 '+stamp+'）.pdf')
        checked_copy(path,backup)
        created=backup.stat(follow_symlinks=False)
        if fingerprint(backup)!=initial or fingerprint(path)!=initial:
            raise ValueError(f'未通过备份校验，原件未改动。请检查备份。\n{backup}')
        try:
            os.replace(staged,path)
        except OSError as exc:
            raise OSError(f'无法替换原件，保留了本次备份。\n{backup}\n{exc}') from exc

        # Verify the saved file itself, not only the temporary PDF.
        try:
            verify(path,total,planned)
        except Exception as exc:
            raise RuntimeError(f'原件已替换，但回读校验失败。请检查 PDF，备份已保留。\n{backup}\n{exc}') from exc
        try:
            # A sync client or another program may have replaced the temporary backup.
            if (not os.path.samestat(created,backup.stat(follow_symlinks=False))
                    or fingerprint(backup)!=initial):
                return backup
            backup.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return backup
        return None

def write_increment(reader,planned,staged):
    # Build only the new bookmark tree. Refer to the existing page objects by ID.
    # Do not expand or re-encode streams from the source file.
    from pypdf.generic import (DictionaryObject, ArrayObject, NameObject as N, NumberObject as Num,
        TextStringObject, IndirectObject, NullObject)
    trailer=reader.trailer
    start=max([int(trailer['/Size'])-1,*reader.xref_objStm.keys(),
               *(k for g in reader.xref if g!=65535 for k in reader.xref[g])])+1
    if start>=10_000_000:raise ValueError('PDF 索引异常，未保存。')
    objs=[]
    def add(obj):
        ref=IndirectObject(start+len(objs),0,reader)
        objs.append(obj)
        return ref
    catalog=DictionaryObject()
    catalog.update(reader.root_object)
    root=add(catalog)
    outlines=DictionaryObject({N('/Type'):N('/Outlines')})
    outline_ref=add(outlines)
    catalog[N('/Outlines')]=outline_ref
    parents=[(outlines,outline_ref)]
    kids={}
    for depth,title,num in planned:
        parents=parents[:depth]
        parent,pref=parents[-1]
        dest=reader.pages[num-1].indirect_reference
        if not dest:raise ValueError('PDF 缺少页面引用。')
        item=DictionaryObject({N('/Title'):TextStringObject(title),N('/Parent'):pref,
            N('/Dest'):ArrayObject([dest,N('/XYZ'),Num(0),Num(int(reader.pages[num-1].cropbox.top)+1),NullObject()])})
        ref=add(item)
        siblings=kids.setdefault(pref.idnum,[])
        if siblings:
            prev,prev_ref=siblings[-1]
            prev[N('/Next')]=ref
            item[N('/Prev')]=prev_ref
        else:parent[N('/First')]=ref
        siblings.append((item,ref))
        parent[N('/Last')]=ref
        parents.append((item,ref))
    def counts(node,ref,depth):
        visible=sum(1+counts(k,r,depth+1) for k,r in kids.get(ref.idnum,[]))
        if visible:node[N('/Count')]=Num(-visible if depth==1 else visible)
        return 0 if depth==1 else visible
    counts(outlines,outline_ref,0)
    result=DictionaryObject({N('/Root'):root,N('/Prev'):Num(reader._startxref),N('/Size'):Num(start+len(objs))})
    for field in ['/ID','/Info']:
        if field in trailer:result[N(field)]=trailer.raw_get(field)
    with staged.open('xb') as out:
        reader.stream.seek(0)
        shutil.copyfileobj(reader.stream,out,1024*1024)
        out.write(b'\n')
        offsets=[]
        for j,obj in enumerate(objs,start):
            offsets.append(out.tell())
            out.write(f'{j} 0 obj\n'.encode('ascii'))
            obj.write_to_stream(out)
            out.write(b'\nendobj\n')
        pos=out.tell()
        if pos>=10**10:raise ValueError('PDF 超过此格式可支持的大小。')
        out.write(f'xref\n{start} {len(objs)}\n'.encode('ascii'))
        for offset in offsets:out.write(f'{offset:010d} 00000 n \n'.encode('ascii'))
        out.write(b'trailer\n')
        result.write_to_stream(out)
        out.write(f'\nstartxref\n{pos}\n%%EOF\n'.encode('ascii'))
        out.flush()
        os.fsync(out.fileno())
