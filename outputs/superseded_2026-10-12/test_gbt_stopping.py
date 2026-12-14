import copy
import unittest
from verilog_eval_demo.gbt_stopping import build_dataset


def run():
    return dict(run_id='r1', source='OpenCores', project_id='p', task_id='t',
                policy_id='fixed-actions', checker_contract_id='formal-combinational',
                cap=3, terminal_reason='success', steps=[
                    dict(index=i, success=i == 3, tokens=10, compile_status='pass', features={})
                    for i in range(1, 4)])


class DatasetTest(unittest.TestCase):
    def test_future_success_is_label_but_not_feature(self):
        rows = build_dataset([run()])['rows']
        self.assertEqual([r['label'] for r in rows], [1, 1])
        self.assertEqual([r['features']['cumulative_tokens'] for r in rows], [10, 20])
        self.assertNotIn('success', rows[0]['features'])

    def test_cap_state_excluded(self):
        r = run(); r['steps'][-1]['success'] = False; r['terminal_reason'] = 'cap'
        rows = build_dataset([r])['rows']
        self.assertEqual([x['label'] for x in rows], [0, 0])

    def test_missing_unsolved_continuation_excluded(self):
        r = run(); r['steps'][-1]['success'] = False; r['terminal_reason'] = 'cap'
        r['steps'][1]['evidence_missing'] = True
        self.assertEqual(build_dataset([r])['rows'], [])

    def test_early_stop_not_negative_label(self):
        r = run(); r['steps'] = r['steps'][:2]; r['terminal_reason'] = 'saturation'
        self.assertEqual(build_dataset([r])['rows'], [])

    def test_task_total_weight_across_seeds(self):
        a = run(); b = copy.deepcopy(a); b['run_id'] = 'r2'
        self.assertAlmostEqual(sum(r['weight'] for r in build_dataset([a,b])['rows']), 1)

    def test_evaluation_source_refused(self):
        r = run(); r['source'] = 'VerilogEval'
        with self.assertRaises(ValueError): build_dataset([r])

    def test_future_feature_refused(self):
        r = run(); r['steps'][0]['features']['eventual_solve_step'] = 3
        with self.assertRaises(ValueError): build_dataset([r])

    def test_mixed_contracts_refused(self):
        a = run(); b = copy.deepcopy(a); b['run_id'] = 'r2'; b['checker_contract_id'] = 'simulation'
        with self.assertRaises(ValueError): build_dataset([a,b])
