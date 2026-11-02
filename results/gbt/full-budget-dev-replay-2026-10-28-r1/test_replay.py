import copy, importlib.util, math, pathlib, sys, unittest
HERE=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import replay as B
import stopping_dataset as SD
import stopping_eval as SE

def rec(i,**changes):
 r={'iteration':i,'compile_ok':True,'pass':False,'metric':{'mismatch_frac':0.5/i,'frac_comparable':True},'context_after':{'no_improvement_streak':i-1},'current_rung':0,'coordinator_action':'repair_in_place','generation_calls':[{'input_tokens':10,'output_tokens':20,'done_reason':'stop'}],'reflection_call':{'input_tokens':3,'output_tokens':4}}
 r.update(changes);return r

class BridgeTest(unittest.TestCase):
 def test_matches_training_feature_definitions_on_complete_prefix(self):
  rs=[rec(1),rec(2,compile_ok=False,metric={'mismatch_frac':None}),rec(3)]
  codes=['module x; endmodule','module x; wire a; endmodule','module x; wire b; endmodule']
  cs=[SD.Cand(iteration=r['iteration'],success=False,sim_pass=False,compiled=r['compile_ok'],mismatch_frac=B.frac(r),sim_unknown=False,outputs_mismatching_frac=None,first_mismatch_index=None,no_improvement_streak=r['context_after']['no_improvement_streak'],rung=r['current_rung'],action=r['coordinator_action'],duplicates=0,truncations=0,tokens=37,code=c,formal=None,gate_decision=None,cex_output_bit_fraction=None,sim_s=0,formal_s=None) for r,c in zip(rs,codes)]
  for i in range(1,4):
   actual=B.features(rs[:i],20,codes[:i]);expected=SD.features_at(cs[:i],20)
   self.assertEqual(actual,{n:expected[n] for n in B.HISTORY+B.SIM})
 def test_future_edits_do_not_change_prefix_prediction_inputs(self):
  rs=[rec(1),rec(2),rec(3)];codes=['a','b','c']
  before=B.features(rs[:2],20,codes[:2]);rs[2]['metric']['mismatch_frac']=999;codes[2]='future secret'
  self.assertEqual(before,B.features(rs[:2],20,codes[:2]))
 def test_old_missing_truncation_is_not_fabricated_zero(self):
  r=rec(1);del r['generation_calls'][0]['done_reason']
  self.assertIsNone(B.features([r],20,['x'])['truncated_generations_so_far'])
 def test_noncomparable_simulation_is_missing(self):
  r=rec(1,metric={'mismatch_frac':0.1,'frac_comparable':False})
  self.assertIsNone(B.features([r],20,['x'])['sim_mismatch_fraction'])
 def test_missing_code_is_missing_not_empty_source(self):
  f=B.features([rec(1),rec(2)],20,['x',None])
  for n in ('candidate_lines','min_novelty','last_edit_fraction'):self.assertIsNone(f[n])
 def test_gated_input_refused(self):
  with self.assertRaises(ValueError):B.features([rec(1,formal_gate={'contract':'formal_gate/v4'})],20,['x'])
 def test_reflection_paid_and_success_always_precedes_stop(self):
  c1=SE.Candidate(1,False,'FUNCTIONAL',0.5,0,0,'repair',0,37)
  c2=SE.Candidate(2,True,'PASS',0,0,0,'repair',0,30)
  run=SE.ProblemRun('p',(c1,c2),'verifier_pass',0)
  early=SE.replay_problem(run,SE.Rule('force',lambda _:True));self.assertEqual(early.tokens,37);self.assertFalse(early.solved)
  passed=SE.replay_problem(SE.ProblemRun('p',(SE.Candidate(1,True,'PASS',0,0,0,'generate',0,30),),'verifier_pass',0),SE.Rule('force',lambda _:True))
  self.assertTrue(passed.solved)

if __name__=='__main__':unittest.main()
