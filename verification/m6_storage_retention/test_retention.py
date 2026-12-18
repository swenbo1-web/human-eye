"""Use temporary, synthetic inputs only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import os
import tempfile
import unittest
import scratch
import cold
import retention as r


class Storage(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory(prefix="m6-storage-test-")
        self.root = Path(self.sandbox.name).resolve()
        self.path = self.root/"data"
        self.src = b"analysis log content\n"*19000
        self.path.write_bytes(self.src)
        self.h = r.sha(self.src)
        self.args = len(self.src),self.h

    def tearDown(self):
        for p in self.root.iterdir():
            if p.is_file() and not p.is_symlink() and not p.stat().st_mode & 0o200:
                os.chmod(p,0o600)
        self.sandbox.cleanup()

    def test_scope(self):
        for k in ("../bad","/absolute","a\\..\\b","Z:/xyz","data:ads","a//b","x. ","a/*"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                r.safe(self.root,k)
        self.assertEqual(r.safe(self.root,"data"),self.path)

    def test_policy(self):
        for k in ("inputs/input.blend","delivery/source.blend","engineering/delivery/portrait.png",
                  "engineering/selected/portrait.png","source/CONTROL.blend","fixture/a.npz",
                  "presentation/source.blend","user/portrait.png","consumer/formal/output.blend"):
            self.assertIsNone(cold.eligible(k))
        self.assertEqual(cold.eligible("runtime/A/native/input.blend"),"input.blend")
        self.assertIsNone(cold.eligible("engineering/formal/sample.png"))

    def test_change(self):
        self.path.write_bytes(bytes(len(self.src)))
        with self.assertRaises(ValueError):
            r.check(self.path,*self.args)

    def test_strict_recovery(self):
        with self.assertRaises(FileExistsError):
            r.restore_one(self.path,self.src,*self.args)
        with self.assertRaises(ValueError):
            r.restore_one(self.root/"bad",b"bad",*self.args)
        self.assertFalse((self.root/"bad").exists())
        r.restore_one(self.root/"new",self.src,*self.args)

    def test_pin(self):
        f = self.root/"index"
        h = r.write(f,{"a":1})
        self.assertEqual(r.locked(f,h),{"a":1})
        f.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            r.locked(f,h)

    def test_existing_link(self):
        os.link(self.path,self.root/"dup")
        with self.assertRaises(ValueError):
            r.check(self.path,*self.args)

    @unittest.skipUnless(os.name=="nt","NTFS only")
    def test_merge(self):
        ps = [self.path,self.root/"b",self.root/"c"]
        for p in ps[1:]:
            p.write_bytes(self.src)
        rows = [cold.pin(p,*self.args) for p in ps]
        self.assertGreater(cold.merge(ps,rows),0)
        for p in ps:
            self.assertTrue(p.samefile(self.path))
            self.assertEqual(p.read_bytes(),self.src)
            self.assertTrue(p.stat().st_file_attributes & 1)
        with self.assertRaises(ValueError):
            cold.merge(ps,rows)

    @unittest.skipUnless(os.name=="nt","NTFS only")
    def test_changed_after_plan(self):
        p = self.root/"other"
        p.write_bytes(self.src)
        ps = [self.path,p]
        rows = [cold.pin(t,*self.args) for t in ps]
        p.write_bytes(b"z"*len(self.src))
        with self.assertRaises(ValueError):
            cold.merge(ps,rows)
        self.assertFalse(p.samefile(self.path))

    @unittest.skipUnless(os.name=="nt","NTFS only")
    def test_pack(self):
        row = cold.pin(self.path,*self.args)
        self.assertGreater(cold.compress(self.path,row),0)
        self.assertEqual(self.src,self.path.read_bytes())

    @unittest.skipUnless(os.name=="nt","NTFS only")
    def test_alt_stream(self):
        Path(str(self.path)+":mark").write_bytes(b"private")
        with self.assertRaises(ValueError):
            cold.pin(self.path,*self.args)


class Rotation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="m6-rotation-")
        self.root=Path(self.tmp.name).resolve()
        self.run="M6-PILOT-001"
        self.src=self.root/self.run
        self.src.mkdir()
        self.work=scratch.begin(self.root,self.run)
        self.original=self.src/"data"
        self.original.write_bytes(b"test")
        self.copy=self.work/"copies"/"data"
        self.copy.write_bytes(self.original.read_bytes())
        self.cache=self.work/"cache"/"trial.pyc"
        self.cache.write_bytes(b"cache")

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self):
        return scratch.prepare(self.root,self.run)["key"]

    def apply(self,key):
        return scratch.execute(self.root,self.run,key)

    def test_full(self):
        key=self.plan()
        self.assertTrue(self.copy.exists())
        result=self.apply(key)
        self.assertEqual(result["removed"],2)
        self.assertTrue(result["complete"])
        self.assertTrue(self.original.exists())
        self.assertFalse(self.cache.exists())
        with self.assertRaises(ValueError):
            self.apply(key)
        self.assertEqual(self.apply(self.plan())["removed"],0)

    def test_stale(self):
        key=self.plan()
        self.original.write_bytes(b"diff")
        with self.assertRaises(ValueError):
            self.apply(key)
        self.assertTrue(self.cache.exists())
        self.assertTrue(self.copy.exists())

    def test_mixed(self):
        user=self.work/"cache"/"current.blend"
        user.write_bytes(b"file")
        unique=self.work/"copies"/"unique.json"
        unique.write_bytes(b"keep")
        result=self.apply(self.plan())
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["held"]),2)
        self.assertEqual(user.read_bytes(),b"file")
        self.assertEqual(unique.read_bytes(),b"keep")

    def test_extra_link(self):
        extra=self.work/"cache"/"alias.tmp"
        os.link(self.original,extra)
        result=self.apply(self.plan())
        self.assertTrue(extra.exists())
        self.assertFalse(result["complete"])

    def test_wrong_plan(self):
        self.plan()
        with self.assertRaises(ValueError):
            self.apply("0"*64)
        self.assertTrue(self.cache.exists())

    def test_different_ledger(self):
        key=self.plan()
        (self.work/"owner.json").write_bytes(b"{}")
        with self.assertRaises((ValueError,KeyError)):
            self.apply(key)
        self.assertTrue(self.copy.exists())


if __name__=="__main__":
    unittest.main()
