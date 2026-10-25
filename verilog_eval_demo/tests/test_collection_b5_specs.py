"""Provenance and related-source safeguards for the r5/B5 task pool."""
import hashlib,json
from pathlib import Path
import unittest
from verilog_eval_demo import pilot_batch as PB
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
ROOT=Path(__file__).resolve().parents[2]
SPECS=ROOT/'verilog_eval_demo/task_specs'
class B5SpecsTest(unittest.TestCase):
    def test_related_families_are_explicit(self):
        rules=json.loads((SPECS/'source_families.json').read_text())
        m=rules['project_to_family']
        self.assertEqual(m['caliptra-rtl'],m['zipcpu'])
        self.assertEqual(m['cv32e40p'],m['fpu_div_sqrt_mvp'])
        self.assertEqual(m['jt12'],m['jt51'])
        for evidence in rules['evidence']:
            p=ROOT/evidence['source']
            if p.exists():self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),evidence['sha256'])

    def test_all_controls_follow_the_frozen_language(self):
        for tid in PB.BATCHES['collection_b5'].tasks:
            s=TP.load_spec(SPECS/f'{tid}.json')
            self.assertEqual([c['expect'] for c in s['validation_candidates']],['correct','wrong','wrong','wrong'])
            for c in s['validation_candidates']:
                self.assertEqual(LC.scan(c['code']),[],(tid,c['id']))
                if c['expect']=='wrong':self.assertGreater(c['predicted_exposure']['v5_vectors_distinguishing'],0)
            self.assertEqual(s['provenance']['screening_record'],'verilog_eval_demo/task_specs/source_audit/r5_offline.json')

    def test_new_sources_and_pins(self):
        audit=json.loads((SPECS/'source_audit/r5_offline.json').read_text())
        self.assertEqual(audit['summary']['by_status'],{'eligible_pending_tools':7})
        tool=json.loads((SPECS/'source_audit/r5_tools_checker_v3.json').read_text())
        self.assertEqual(tool['failed'],[]);self.assertEqual(len(tool['ok']),7)
        old={t for name in ('collection_b1','collection_b2','collection_b3','collection_b4') for t in PB.BATCHES[name].tasks}
        self.assertFalse(old & set(PB.BATCHES['collection_b5'].tasks))
        for tid in PB.BATCHES['collection_b5'].tasks:
            s=TP.load_spec(SPECS/f'{tid}.json');self.assertEqual(s['provenance']['source'],'GitHub')
            self.assertNotIn('verilog-eval',s['provenance']['project_url'].lower())
if __name__=='__main__':unittest.main()
