import unittest
import handoff
import flash

class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.body={"one/run.py":"\n".join("value_"+str(i) for i in range(1,25)),
                   "two/run.py":"line 1\n"+"a"*800}
    def test_many_ranges(self):
        refs=handoff.verify_refs([dict(path="F1",start=i,end=i) for i in range(1,22,2)],self.body)
        self.assertEqual(len(refs),11)
        self.assertIn("value_21",refs[-1])
    def test_overlaps(self):
        refs=handoff.verify_refs([dict(path="F1",start=2,end=5),dict(path="F1",start=4,end=6)],self.body)
        self.assertEqual(len(refs),1)
        self.assertIn(":2-6\n",refs[0])
    def test_invalid_not_fabricated(self):
        bad=[None,dict(path="F1",start=1,end=999),dict(path="../run.py",line=1),
             dict(path="run.py",line=1),dict(path="F2",quote="fake",start=1,end=1)]
        self.assertEqual(handoff.verify_refs(bad,self.body),[])
        self.assertEqual(handoff.verify_refs(None,self.body),[])
        evidence=handoff.local_evidence(handoff.snippets(self.body,[]))
        self.assertIn("待核对",evidence[0])
    def test_legacy_and_long_quotes(self):
        refs=handoff.verify_refs([dict(path="F2",quote="a"*800),dict(path="F1",quote="2: value_2")],self.body)
        self.assertEqual(len(refs),2)
    def test_large_and_sensitive(self):
        s="x"*32000
        self.assertEqual(flash.prepare(s,None,workbench=True),s)
        with self.assertRaises(ValueError):flash.prepare(s+"\npassword=example",None,workbench=True)
        with self.assertRaises(ValueError):flash.prepare(s,None)
    def test_workbench_config(self):
        import engines,tempfile
        with tempfile.TemporaryDirectory() as wd:
            for name,timeout in engines.DS_SPECS.values():
                patch=engines.HERE/"provider-defaults"/name
                self.assertNotIn("maxTokens:",patch.read_text("utf-8-sig"))
                if flash.DSH.is_file():flash.check(wd,patch)

