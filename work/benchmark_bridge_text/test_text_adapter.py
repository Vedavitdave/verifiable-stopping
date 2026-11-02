import copy, json, math, pathlib, sys, unittest
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import text_adapter as A
B = A.B
sys.path.insert(0, str(A.ROOT / 'verilog_eval_demo'))
import stopping_dataset as SD
import stopping_eval as SE

TRAIN = A.ROOT / 'results/gbt/text-inputs-b1-b7-2026-11-02-r1'
INV = A.ROOT / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/input_hash_inventory.json'


def rec(i, **kw):
    r = {'record_type': 'iteration', 'iteration': i, 'compile_ok': True, 'pass': False, 'metric': {'mismatch_frac': 0.5 / i, 'frac_comparable': True},
         'context_after': {'no_improvement_streak': i - 1}, 'current_rung': 0, 'coordinator_action': 'repair_in_place',
         'generation_calls': [{'input_tokens': 10, 'output_tokens': 20, 'done_reason': 'stop'}],
         'reflection_call': {'input_tokens': 3, 'output_tokens': 4}, 'compile_output': '',
         'reflection': {'failure_category': 'semantic', 'observed_problem': 'out wrong', 'root_cause': 'bad xor', 'recommended_change': 'fix xor on q', 'confidence': 1.0}}
    r.update(kw); return r


CE = "c.v:3: error: 'q' is not a valid l-value for a procedural assignment."


class TrainingParity(unittest.TestCase):
    """Replay text inputs reproduce the stored training inputs on the training histories."""
    def test_all_training_rows(self):
        snap = json.loads((TRAIN / 'dataset_snapshot.json').read_text())
        inv = json.loads(INV.read_text())
        paths = {pathlib.Path(p).parent.name: A.ROOT / p for p in inv if p.endswith('/trajectory.jsonl') and '/seed_0/' in p}
        cache = {}; n = 0
        for row in snap['rows']:
            t = row['task_id']
            if t not in cache:
                cache[t] = B.TR.iterations(paths[t])
            recs = cache[t]; i = row['state_index']
            self.assertEqual(recs[i - 1]['iteration'], i)
            got = A.text_inputs(recs[:i])
            self.assertEqual(got, {k: row['features'][k] for k in A.TEXT}, (t, i)); n += 1
        self.assertEqual(n, 449)   # 434 labelled + 15 censored

    def test_history_inputs_match_training_definitions(self):
        rs = [rec(1), rec(2, compile_ok=False, metric={'mismatch_frac': None}, compile_output=CE), rec(3)]
        codes = ['module x; endmodule', 'module x; wire a; endmodule', 'module x; wire b; endmodule']
        cs = [SD.Cand(iteration=r['iteration'], success=False, sim_pass=False, compiled=r['compile_ok'], mismatch_frac=B.frac(r), sim_unknown=False,
                      outputs_mismatching_frac=None, first_mismatch_index=None, no_improvement_streak=r['context_after']['no_improvement_streak'],
                      rung=r['current_rung'], action=r['coordinator_action'], duplicates=0, truncations=0, tokens=37, code=c, formal=None,
                      gate_decision=None, cex_output_bit_fraction=None, sim_s=0, formal_s=None) for r, c in zip(rs, codes)]
        for i in range(1, 4):
            f = A.features(rs[:i], 20, codes[:i]); exp = SD.features_at(cs[:i], 20)
            self.assertEqual({n: f[n] for n in A.HISTORY}, {n: exp[n] for n in A.HISTORY})
            self.assertEqual(tuple(f), A.CONTRACT_NAMES)

    def test_model_feature_order_is_training_order(self):
        plan = json.loads((TRAIN / 'plan.json').read_text())
        for arm in ('history', 'history_text'):
            self.assertEqual(list(A.TextPredictor(arm).names), plan['arms'][arm])


class Prefix(unittest.TestCase):
    def test_later_attempts_cannot_change_earlier_inputs_or_scores(self):
        rs = [rec(1, compile_ok=False, compile_output=CE), rec(2), rec(3)]; codes = ['a', 'b', 'c']
        m = A.TextPredictor('history_text')
        f1 = A.features(rs[:2], 20, codes[:2]); p1 = m.predict(f1)
        rs[2].update(compile_ok=False, compile_output=CE, reflection={'failure_category': 'x', 'recommended_change': 'fix xor on q'}, **{'pass': True})
        codes[2] = 'future'
        self.assertEqual(f1, A.features(rs[:2], 20, codes[:2])); self.assertEqual(p1, m.predict(f1))
        self.assertEqual(A.TIC.eight(A._run_records(rs)[1]), A.text_inputs(rs[:2]))

    def test_inputs_not_mutated(self):
        rs = [rec(1, compile_ok=False, compile_output=CE), rec(2)]; snap = copy.deepcopy(rs)
        A.features(rs, 20, ['a', 'b']); self.assertEqual(rs, snap)


class Missing(unittest.TestCase):
    def test_absent_none_or_empty_reflection_are_identical_and_missing(self):
        base = rec(1); a = copy.deepcopy(base); del a['reflection']
        b = rec(1, reflection=None); c = rec(1, reflection={})
        outs = [A.text_inputs([x]) for x in (a, b, c)]
        self.assertTrue(outs[0] == outs[1] == outs[2])
        for n in ('refl_max_similarity_to_earlier', 'refl_same_category_streak', 'refl_cites_error_identifier'):
            self.assertIsNone(outs[0][n])

    def test_absent_or_empty_compiler_text_is_missing_not_failure_class(self):
        a = rec(1, compile_ok=False); del a['compile_output']
        b = rec(1, compile_ok=False, compile_output=None); c = rec(1, compile_ok=False, compile_output='')
        outs = [A.text_inputs([x]) for x in (a, b, c)]
        self.assertTrue(outs[0] == outs[1] == outs[2])
        for n in ('ce_local', 'ce_constant_index', 'ce_syntax', 'ce_seen_before', 'ce_same_as_previous_failure'):
            self.assertIsNone(outs[0][n])

    def test_missing_becomes_nan_like_training_matrix(self):
        m = A.TextPredictor('history_text'); f = A.features([rec(1)], 20, ['x'])
        row = m.row(f)
        for n, v in zip(m.names, row):
            if f[n] is None: self.assertTrue(math.isnan(v))
        self.assertEqual(m.predict(f), float(m.artifact['pipeline'].predict_proba([row])[0, m.positive]))

    def test_contract_guards(self):
        import shutil, tempfile
        with tempfile.TemporaryDirectory() as d:   # an old reduced_numeric_inputs/v1 artifact under the new name
            shutil.copy(A.ROOT / 'results/gbt/transfer-inputs-b1-b5-2026-10-28-r1/repair_history.joblib', pathlib.Path(d) / 'history.joblib')
            with self.assertRaisesRegex(ValueError, 'contract'): A.TextPredictor('history', d)
        with self.assertRaisesRegex(ValueError, 'contract'): B.Predictor(TRAIN / 'history_text.joblib')   # old bridge refuses new models
        m = A.TextPredictor('history'); f = A.features([rec(1)], 20, ['x']); f.pop('ce_syntax')
        with self.assertRaises(ValueError): m.predict(f)
        with self.assertRaises(ValueError): A.features([rec(1, formal_gate={'contract': 'formal_gate/v4'})], 20, ['x'])


class Accounting(unittest.TestCase):
    def test_reflection_charged_before_stop_and_pass_wins(self):
        c1 = SE.Candidate(1, False, 'FUNCTIONAL', 0.5, 0, 0, 'repair', 0, 37)   # 30 generation + 7 reflection
        c2 = SE.Candidate(2, True, 'PASS', 0, 0, 0, 'repair', 0, 30)
        early = SE.replay_problem(SE.ProblemRun('p', (c1, c2), 'verifier_pass', 0), SE.Rule('force', lambda _: True))
        self.assertEqual(early.tokens, 37); self.assertFalse(early.solved)
        passed = SE.replay_problem(SE.ProblemRun('p', (SE.Candidate(1, True, 'PASS', 0, 0, 0, 'generate', 0, 30),), 'verifier_pass', 0), SE.Rule('force', lambda _: True))
        self.assertTrue(passed.solved)

    def test_loader_charges_reflection_tokens_to_candidate(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'p'; p.mkdir()
            r = rec(1)
            (p / 'trajectory.jsonl').write_text(json.dumps(r) + '\n' + json.dumps({'record_type': 'termination', 'termination_reason': 'hard_safety_cap(20)'}) + '\n')
            self.assertEqual(SE.load_problem(p / 'trajectory.jsonl').candidates[0].tokens, 37)


if __name__ == '__main__':
    unittest.main()
