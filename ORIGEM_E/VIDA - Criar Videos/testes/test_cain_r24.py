"""Standalone synthetic CAIN contract test. No corpus or protected GEP."""
from pathlib import Path
from contextlib import closing
import copy,sys,tempfile,unittest,sqlite3,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nucleo import cain_edit,motor
class CainEdit(unittest.TestCase):
 def test_proposal(self):
  with tempfile.TemporaryDirectory() as d:
   p={"formato":{"largura":160,"altura":120,"fps":8},"cenas":[{"duracao":1,"camera":"fixa","transicao":"corte"} for _ in range(3)],"som":{"sfx":[]}}
   original=copy.deepcopy(p)
   self.assertEqual(cain_edit.alternatives(d,p,[d],[],0),[])
   self.assertFalse((Path(d)/"cain-r24").exists())
   v=cain_edit.alternatives(d,p,[d],[],4);self.assertGreaterEqual(len(v),2)
   self.assertEqual(p,original)
   self.assertEqual(len(set(cain_edit.ident(x["plano"],[d]) for x in v)),len(v))
   self.assertFalse(cain_edit.feedback(d,v[0]["cain_receipt"],9))
   w=cain_edit.alternatives(d,p,[d],v,4)
   self.assertTrue(set(cain_edit.ident(x["plano"],[d]) for x in v).isdisjoint(cain_edit.ident(x["plano"],[d]) for x in w))
   with self.assertRaises(ValueError):cain_edit.alternatives(d,dict(p,cenas=[{"imagem":str(Path(d)/"missing.png"),"duracao":1}]),[d],[],4)
   with closing(cain_edit.db_at(d)) as db:self.assertEqual(db.execute("pragma integrity_check").fetchone(),("ok",))
if __name__=="__main__":unittest.main()
