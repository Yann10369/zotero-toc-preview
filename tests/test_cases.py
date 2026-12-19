import os
import tempfile
import threading
import unittest
from concurrent.futures import CancelledError
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject
from pypdf.annotations import Text
import engine as e

def parse(lines, native=(), offset=0):
    return e.parse({n:[(x,.1+i*.04,t,p,[]) for i,(x,t,p) in enumerate(page)] for n,page in enumerate(lines)},native,offset,'zh-Hans-CN')

class Parsing(unittest.TestCase):
    def test_mirrored_pages(self):
        rows,_,_=parse([[(.11,'第1章 开篇',1),(.15,'1.1范围',1),(.19,'1.1.1特点',2)],
                        [(.17,'1.1.2材料',2),(.13,'1.2观察',3),(.09,'第2章 结论',5)]])
        self.assertEqual([v.level for v in rows],[1,2,3,3,2,1])
        self.assertTrue(rows[3].title.startswith('1.1.2 '))

    def test_explicit_skipped_number(self):
        rows,_,_=parse([[(.1,'第1章 开篇',1),(.15,'1.1定义',1),(.15,'1.3练习',4)]])
        self.assertEqual(rows[2].title,'1.3 练习')
        self.assertIn('编号不连续',rows[2].note)

    def test_majority_offset(self):
        native=[e.Entry(1,f'第{i}章',v) for i,v in enumerate([8,10,20],1)]
        rows,offset,votes=parse([[(.1,'第1章',1),(.1,'第2章',3),(.1,'第3章',5)]],native,2)
        self.assertEqual((offset,votes),(7,2))

    def test_tie_keeps_manual_offset(self):
        native=[e.Entry(1,'第1章',8),e.Entry(1,'第2章',11)]
        _,offset,votes=parse([[(.1,'第1章',1),(.1,'第2章',3)]],native,3)
        self.assertEqual((offset,votes),(3,0))

    def test_missing_page_bracketed_by_equals(self):
        rows,_,_=parse([[(.1,'第1章',3),(.15,'1.1定义',0),(.15,'1.2范围',3)]])
        self.assertEqual(rows[1].page,3)
        self.assertIn('推测页码',rows[1].note)

    def test_unknown_page_stays_invalid(self):
        rows,_,_=parse([[(.1,'第1章',8),(.15,'1.1定义',0),(.15,'1.2范围',12)]])
        self.assertIn(1,e.problems(rows,15,0))

    def test_unnumbered_same_page(self):
        self.assertFalse(e.problems([e.Entry(1,'目录',3),e.Entry(2,'摘要',3)],3,0))

    def test_max_depth_and_text(self):
        good=[e.Entry(i,'内容',i) for i in range(1,7)]
        self.assertFalse(e.problems(good,10,0))
        self.assertIn(6,e.problems(good+[e.Entry(7,'内容',7)],10,0))
        for s in ['','   ','bad\x00text','a\nb']:
            self.assertIn(0,e.problems([e.Entry(1,s,1)],10,0))

    def test_bookends(self):
        old=[e.Entry(1,'目录',2,original=True),e.Entry(1,'旧章',4,original=True),e.Entry(1,'附录',11,original=True)]
        kept=e.keep_margins([e.Entry(1,'新章',1),e.Entry(2,'习题',6)],old,3)
        self.assertEqual([e.destination(v,3) for v in kept],[2,4,9,11])

    def test_blank_image(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(e.prepare(Image.new('L',(100,200),255),Path(temp),1),[])

    def test_malformed_row(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'words.txt'
            path.write_text('0,1,2,4,１\n10,1,2,4,2,3\n0,220,1,2,skip',encoding='utf-8')
            self.assertEqual([t for x,w,t in e.wordrows(path,1)[0]],['1','2,3'])

class FileCases(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'书 & example [7].pdf'
        writer=PdfWriter()
        for _ in range(8):writer.add_blank_page(320,450)
        writer.pages[3].rotate(90)
        writer.add_annotation(2,Text(rect=(10,20,40,60),text='Keep me!'))
        writer.add_metadata({'/Title':'Spring 春'})
        writer.add_outline_item('目录',1)
        writer.add_outline_item('第1章 花',3)
        writer.add_outline_item('第2章 果',5)
        writer.write(self.path)
        writer.close()
        self.initial=e.fingerprint(self.path)
        self.rows=[e.Entry(1,'第一章',1),e.Entry(2,'1.1 中文 / English (ABC) & ①',2)]

    def test_native_defaults(self):
        total,native,start,end,p1=e.inspect_book(self.path)
        self.assertEqual((total,len(native),start,end,p1),(8,3,2,3,4))

    def test_preserve_metadata_annotations_rotation(self):
        e.save(self.path,self.rows,8,3,self.initial)
        reader=PdfReader(self.path)
        self.assertEqual(reader.metadata.title,'Spring 春')
        self.assertEqual(reader.pages[3].rotation,90)
        self.assertEqual(reader.pages[2]['/Annots'][0].get_object()['/Contents'],'Keep me!')
        self.assertEqual(reader.outline[1][0].title,self.rows[1].title)
        self.assertEqual(reader.get_destination_page_number(reader.outline[1][0]),4)

    def test_encrypted(self):
        encrypted=self.path.with_name('encrypted.pdf')
        w=PdfWriter()
        w.add_blank_page(240,320)
        w.encrypt('demo')
        w.write(encrypted)
        w.close()
        before=e.fingerprint(encrypted)
        with self.assertRaisesRegex(ValueError,'加密'):
            e.save(encrypted,self.rows[:1],1,0,before)
        self.assertEqual(e.fingerprint(encrypted),before)

    def test_form_declined(self):
        writer=PdfWriter()
        writer.add_blank_page(120,200)
        writer.root_object[NameObject('/AcroForm')]=DictionaryObject()
        writer.write(self.path);writer.close()
        before=e.fingerprint(self.path)
        with self.assertRaisesRegex(ValueError,'表单'):
            e.save(self.path,self.rows[:1],1,0,before)
        self.assertEqual(e.fingerprint(self.path),before)

    def test_hard_link_copy_only(self):
        linked=self.path.with_name('twin.pdf')
        try:os.link(self.path,linked)
        except OSError:self.skipTest('No hard links here')
        with self.assertRaisesRegex(ValueError,'另存'):
            e.save(self.path,self.rows,8,0,self.initial)
        self.assertEqual(e.fingerprint(linked),self.initial)

    def test_bad_extension(self):
        destination=self.path.with_suffix('.txt')
        with self.assertRaisesRegex(ValueError,'pdf'):
            e.save(self.path,self.rows,8,0,self.initial,destination)
        self.assertFalse(destination.exists())

    def test_file_changed_before_save(self):
        self.path.write_bytes(b'Externally replaced')
        with self.assertRaisesRegex(ValueError,'其他程序'):
            e.save(self.path,self.rows,8,0,self.initial)
        self.assertEqual(self.path.read_bytes(),b'Externally replaced')

    def test_early_cancel(self):
        event=threading.Event();event.set()
        with self.assertRaises(CancelledError):
            e.scan(self.path,1,1,0,[],'en-US',lambda _:None,event)

    def test_invalid_scan_ranges(self):
        for a,b in [(0,1),(1,9),(3,2),(1,25)]:
            with self.assertRaises(ValueError):
                e.scan(self.path,a,b,0,[],'en-US',lambda _:None,threading.Event())

    def test_no_ink_never_starts_ocr(self):
        with patch.object(e,'recognize') as ocr:
            with self.assertRaisesRegex(ValueError,'目录行'):
                e.scan(self.path,2,2,0,[],'en-US',lambda _:None,threading.Event())
            ocr.assert_not_called()

    def test_io_failure_no_leftovers(self):
        with patch.object(e.shutil,'copyfileobj',side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError,'disk full'):
                e.save(self.path,self.rows,8,0,self.initial)
        self.assertEqual([self.path],list(self.path.parent.iterdir()))
        self.assertEqual(self.initial,e.fingerprint(self.path))
