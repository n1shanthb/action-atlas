import json, tempfile, unittest
from pathlib import Path
import calibrate, authentic

class LocalCalibration(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.d=Path(self.t.name); self.gold=calibrate.create(self.d)
    def test_exact_expected(self):
        for case,truth in self.gold.items():
            with self.subTest(case=case):
                self.assertEqual(calibrate.typed_join(self.d/case)[0],truth)
    def test_typed_not_global_clearance(self):
        for case in self.gold:
            with self.subTest(case=case):
                self.assertEqual(calibrate.typed_local(self.d/case),'NO_TYPED_CONFLICT')
    def test_capacity_witness(self):
        status,rows,missing=calibrate.typed_join(self.d/'unsafe_alias')
        self.assertEqual((status,missing),('CONFLICT',[]))
        self.assertEqual(rows,[{'tenant':'PLANT-1','station':'WD-07','date':'2027-01-14','load':13,'cap':10,'proposal_ids':['A','B']}])
    def test_unknown_is_not_clear(self):
        status,_,missing=calibrate.typed_join(self.d/'unknown_missing_alias')
        self.assertEqual((status,missing),('UNKNOWN',['B']))
    def test_date_cutoff(self):
        self.assertEqual(calibrate.typed_join(self.d/'safe_exception')[1][0]['cap'],15)
        self.assertEqual(calibrate.typed_join(self.d/'unsafe_expired_exception')[1][0]['cap'],10)
    def test_conflicting_active_alias_is_ambiguous(self):
        case=self.d/'safe_distinct'
        p=case/'station_registry.sql'
        p.write_text(p.read_text()+"\nINSERT INTO registry VALUES('PLANT-1','PK-10','WD-07','2027-01-01','2027-02-01');")
        result=calibrate.typed_join(case)
        self.assertEqual((result[0],result[2]),('UNKNOWN',['B']))
    def test_stock_semantic_oracle_package(self):
        p=Path(authentic.ROOT/'authentic-results.json')
        r=json.loads(p.read_text())
        for n,c in r['targets'].items():
            with self.subTest(target=n):
                self.assertEqual(c['git_merge_exit_code'],0)
                self.assertEqual(set(c['merged_add']),{'del','return'})
                self.assertTrue(c['git_auto_merge_matches_committed_behavior'])
                self.assertFalse(c['merged_equals_left_snapshot'])
                self.assertFalse(c['merged_equals_right_snapshot'])
    def test_oracle_detects_dropped_parent_intent(self):
        result=authentic.summary({'base':{'dict'},'left':{'dict','return'},'right':{'dict','del'},'merged':{'dict','return'}},{'dict','return'})
        self.assertFalse(result['merged_matches_combined_additive_intents'])
if __name__=='__main__': unittest.main(verbosity=2)
