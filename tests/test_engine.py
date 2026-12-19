import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import engine as e
from pypdf import PdfWriter

class Bookmarks(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.path=self.root/'测试.pdf'
        w=PdfWriter()
        for _ in range(4):w.add_blank_page(300,400)
        w.write(self.path);w.close()
        self.data=self.path.read_bytes()
        self.initial=e.fingerprint(self.path)
        self.rows=[e.Entry(1,'第一章',1),e.Entry(2,'1.1 标题',1),e.Entry(3,'1.1.1 小节',2)]
        self.plan=[(v.level,v.title,v.page+1) for v in self.rows]

    def update(self):
        return e.save(self.path,self.rows,4,1,self.initial)

    def backups(self):
        return list(self.root.glob('测试（书签备份 *）.pdf'))

    def test_hierarchy(self):
        for bad in [[e.Entry(2,'二级',4)],[e.Entry(1,'一级',0)],
                    [e.Entry(1,'一',4),e.Entry(2,'二',3)],[e.Entry(1,'一',7)]]:
            self.assertTrue(e.problems(bad,6,0))

    def test_copy_and_conflict(self):
        copy=e.save(self.path,self.rows,4,1,self.initial,self.root/'copy.pdf')
        self.assertEqual(self.data,self.path.read_bytes())
        self.assertTrue(copy.read_bytes().startswith(self.data))
        with self.assertRaises(FileExistsError):e.save(self.path,self.rows,4,1,self.initial,copy)
        self.assertEqual(self.backups(),[])
        e.verify(copy,4,self.plan)

    def test_cleanup_follows_final_verification(self):
        older=self.root/'测试（书签备份 上次）.pdf'
        older.write_bytes(self.data)
        real=e.verify
        checked=[]
        def observe(file,total,plan):
            if file==self.path:
                checked.append(file)
                current=[v for v in self.backups() if v!=older]
                self.assertEqual(len(current),1)
                self.assertEqual(current[0].read_bytes(),self.data)
            real(file,total,plan)
        with patch.object(e,'verify',side_effect=observe):
            self.assertIsNone(self.update())
        self.assertEqual(checked,[self.path])
        self.assertEqual(self.backups(),[older])
        self.assertEqual(older.read_bytes(),self.data)
        e.verify(self.path,4,self.plan)
        with self.assertRaises(ValueError):self.update()
        self.assertIsNone(e.save(self.path,self.rows,4,0,e.fingerprint(self.path)))
        e.verify(self.path,4,[(v.level,v.title,v.page) for v in self.rows])
        self.assertEqual(self.backups(),[older])

    def test_staged_verification_failure(self):
        with patch.object(e,'verify',side_effect=ValueError('损坏')):
            with self.assertRaises(ValueError):self.update()
        self.assertEqual(self.path.read_bytes(),self.data)
        self.assertEqual(self.backups(),[])

    def test_final_verification_failure_keeps_backup(self):
        real=e.verify
        def corrupt_destination(file,total,plan):
            if file==self.path:
                plan=plan[:-1]+[(3,'1.1.1 小节',4)]
            real(file,total,plan)
        with patch.object(e,'verify',side_effect=corrupt_destination):
            with self.assertRaisesRegex(RuntimeError,'回读校验失败') as ctx:self.update()
        old,=self.backups()
        self.assertIn(str(old),str(ctx.exception))
        self.assertEqual(old.read_bytes(),self.data)

    def test_replace_failure_keeps_backup(self):
        with patch.object(e.os,'replace',side_effect=PermissionError('busy')):
            with self.assertRaisesRegex(OSError,'无法替换原件'):self.update()
        old,=self.backups()
        self.assertEqual(old.read_bytes(),self.data)
        self.assertEqual(self.path.read_bytes(),self.data)

    def test_cleanup_failure_is_warning(self):
        original=Path.unlink
        def busy(path,*args,**kwargs):
            if '书签备份' in path.name:raise PermissionError('busy')
            return original(path,*args,**kwargs)
        with patch.object(Path,'unlink',busy):
            retained=self.update()
        self.assertEqual(self.backups(),[retained])
        self.assertEqual(retained.read_bytes(),self.data)
        e.verify(self.path,4,self.plan)

    def test_modified_backup_left_alone(self):
        real=e.verify
        def changed(file,total,plan):
            real(file,total,plan)
            if file==self.path:
                old,=self.backups()
                old.write_bytes(b'other data')
        with patch.object(e,'verify',side_effect=changed):
            retained=self.update()
        self.assertEqual(retained.read_bytes(),b'other data')
        e.verify(self.path,4,self.plan)

if __name__=='__main__':unittest.main()
