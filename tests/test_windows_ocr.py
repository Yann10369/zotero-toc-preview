"""Optional Windows integration checks. Creates all example pages at run time."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import sys
import time
import threading
import unittest
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pypdf import PdfReader, PdfWriter
import engine as e

CN = [
    (1, '第1章 植物观察', 1), (2, '1.1 根的结构', 2),
    (3, '1.1.1 根尖', 2), (3, '1.1.2 根毛', 3),
    (2, '1.2 叶片', 4), (3, '1.2.1 叶脉', 5),
    (3, '1.2.2 气孔', 5), (1, '第2章 种子的旅行', 7),
    (2, '2.1 风力传播', 7), (2, '2.2 动物传播', 8),
    (2, '2.3 水流传播', 10), (1, '附录A 实验记录', 12),
]
EN = [
    (1, 'Chapter 1 Light', 1), (2, '1.1 Reflection', 2),
    (3, '1.1.1 Glass', 2), (3, '1.1.2 Water', 3),
    (2, '1.2 Spectrum', 4), (3, '1.2.1 Blue', 5),
    (3, '1.2.2 Green', 6), (1, 'Chapter 2 Sound', 7),
    (2, '2.1 Waves', 7), (2, '2.2 Echoes', 8),
    (2, '2.3 Music', 10), (2, '2.4 Rhythm', 12),
]

def make_pdf(folder, reference, fontname, dots=True, split=False, blur=False, bookmarks=True):
    fonts = Path(os.environ['SystemRoot']) / 'Fonts'
    font = ImageFont.truetype(str(fonts/fontname), 36)
    number = ImageFont.truetype(str(fonts/'times.ttf'), 34)
    groups = [reference[:5], reference[5:]] if split else [reference]
    writer = PdfWriter()
    writer.add_blank_page(width=600, height=850)
    for i,rows in enumerate(groups):
        page = Image.new('RGB',(1320,1870),'white')
        draw = ImageDraw.Draw(page)
        for j,(level,title,n) in enumerate(rows):
            x = 125 + 66*(level-1) + 24*i
            y = 175 + j*82
            draw.text((x,y),title,font=font,fill='black',anchor='lm')
            if dots:
                for k in range(int(x+font.getlength(title))+16, 1110, 12):
                    draw.ellipse((k,y+8,k+2,y+10),fill='black')
            draw.text((1175,y),str(n),font=number,fill='black',anchor='rm')
        if blur:
            page=page.filter(ImageFilter.GaussianBlur(0.85))
        image=folder/f'contents{i}.pdf'
        page.save(image,resolution=150)
        writer.add_page(PdfReader(image).pages[0])
    delta = 1+len(groups)
    for _ in range(12):
        writer.add_blank_page(width=600,height=850)
    if bookmarks:
        writer.add_outline_item('目录',1)
        for level,title,n in reference:
            if level==1:
                writer.add_outline_item(title,n+delta-1)
    book=folder/'Demo & 示例 (1).pdf'
    writer.write(book)
    writer.close()
    return book,delta

@unittest.skipUnless(sys.platform == 'win32' and os.getenv('RUN_OCR')=='1','Requires Windows OCR and RUN_OCR=1')
class WindowsScans(unittest.TestCase):
    def check(self, reference, font, **kwargs):
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            book,delta=make_pdf(folder,reference,font,**kwargs)
            before=e.fingerprint(book)
            total,native,_,_,_=e.inspect_book(book)
            start=time.monotonic()
            lang='en-US' if reference is EN else 'zh-Hans-CN'
            rows,offset,votes=e.scan(book,2,delta,delta,native,lang,lambda _:None,threading.Event())
            level=sum(a.level==b[0] for a,b in zip(rows,reference))
            pages=sum(a.page==b[2] for a,b in zip(rows,reference))
            titles=sum(e.normalized(a.title)==e.normalized(b[1]) for a,b in zip(rows,reference))
            print(self._testMethodName,len(rows),'rows',level,'levels',pages,'pages',titles,'titles',round(time.monotonic()-start,2),'s')
            for a,b in zip(rows,reference):
                if (a.level,a.page,e.normalized(a.title))!=(b[0],b[2],e.normalized(b[1])):
                    print('  OCR',a.level,a.title,a.page,'expected',*b)
            self.assertEqual(before,e.fingerprint(book))
            self.assertEqual(offset,delta)
            self.assertEqual(len(rows),len(reference))
            self.assertGreaterEqual(pages,10)
            self.assertGreaterEqual(level,10)
            self.assertGreaterEqual(titles,8)
            # Simulate human correction of every row before the end-to-end write.
            for entry,(depth,title,page) in zip(rows,reference):
                entry.level,entry.title,entry.page=depth,title,page
            path=e.save(book,rows,total,offset,before,folder/'preview.pdf')
            self.assertEqual(before,e.fingerprint(book))
            e.verify(path,total,[(depth,title,page+delta) for depth,title,page in reference])

    def test_chinese(self): self.check(CN,'simsun.ttc')
    def test_chinese_sans(self): self.check(CN,'msyh.ttc',dots=False,bookmarks=False)
    def test_chinese_split(self): self.check(CN,'simhei.ttf',split=True)
    def test_chinese_blurred(self): self.check(CN,'simsun.ttc',blur=True)
    def test_english(self): self.check(EN,'times.ttf')
    def test_english_split(self): self.check(EN,'arial.ttf',dots=False,split=True,bookmarks=False)
