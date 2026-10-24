"""Qualification and provenance of eight recovered rolling-pool tasks (D-107)."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import pilot_batch as PB

ROOT=Path(__file__).resolve().parents[2]
SPECS=ROOT/'verilog_eval_demo/task_specs'
CFG=PB.BATCHES['collection_b4']
PKG=CFG.package_dir

def load(path):
    return json.loads(path.read_text())

class RollingPoolTest(unittest.TestCase):
    def test_caps_and_disjoint_tasks(self):
        pool=[t for name in ('collection_b1','collection_b2','collection_b3','collection_b4') for t in PB.BATCHES[name].tasks]
        self.assertEqual(len(pool),len(set(pool)))
        projects=Counter(load(SPECS/f'{t}.json')['provenance']['project'] for t in pool)
        self.assertTrue(all(n<=4 for n in projects.values()),projects)
        self.assertEqual(len(CFG.tasks),8)

    def test_related_projects_share_a_group(self):
        specs=[load(SPECS/f'{t}.json') for t in CFG.tasks]
        groups=Counter(s['provenance']['relationship_group'] for s in specs)
        self.assertEqual(groups['jotego'],4)
        self.assertEqual({s['provenance']['project'] for s in specs if s['provenance']['relationship_group']=='jotego'}, {'jt12','jt51'})

    def test_fixed_controls_obey_language_and_have_exposure(self):
        for tid in CFG.tasks:
            s=load(SPECS/f'{tid}.json')
            self.assertLessEqual(sum(p['width'] for p in s['interface'] if p['direction']=='input'),64)
            self.assertEqual([c['expect'] for c in s['validation_candidates']],['correct','wrong','wrong','wrong'])
            for c in s['validation_candidates']:
                self.assertEqual(LC.scan(c['code']),[],(tid,c['id']))
                if c['expect']=='wrong':self.assertGreater(c['predicted_exposure']['v5_vectors_distinguishing'],0)

    def test_audit_and_pins(self):
        report=load(SPECS/'source_audit/r4_offline.json')
        self.assertEqual(report['summary']['by_status'],{'eligible_pending_tools':8})
        tools=load(SPECS/'source_audit/r4_tools_checker_v3.json')
        self.assertEqual(tools['failed'],[])
        self.assertEqual(len(tools['ok']),8)
        pins=load(SPECS/'source_audit/r4_pinned.json')
        for tid in CFG.tasks:
            s=load(SPECS/f'{tid}.json');p=s['provenance']
            self.assertEqual(p['source_sha256'],pins[p['audit_id']])
            src=ROOT/p['local_file']
            if src.exists():self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),p['source_sha256'])

    @unittest.skipUnless(PKG.exists(), 'gitignored task packages unavailable')
    def test_rebuilds_and_description_audits(self):
        with tempfile.TemporaryDirectory() as tmp:
            for tid in CFG.tasks:
                spec=load(SPECS/f'{tid}.json')
                if not (ROOT/spec['provenance']['local_file']).exists():self.skipTest('pinned source unavailable')
                TP.build(SPECS/f'{tid}.json',Path(tmp),version='v5')
                for src in PKG.glob(tid+'_*'):
                    self.assertEqual(src.read_bytes(),(Path(tmp)/src.name).read_bytes(),src.name)
                report=ROOT/f'results/task_packages/{tid}_v5_b4_validation_r1.json'
                if report.exists():self.assertTrue(load(report)['summary']['all_checks_passed'],tid)

if __name__=='__main__':unittest.main()
