import json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import full_budget as F
class FullBudgetGuards(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=pathlib.Path(self.tmp.name)
 def config(self,**kw):
  c={'termination':{'policy':'fixed','n':20},'hard_cap':20,'problems':['dev']};c.update(kw);(self.root/'config.json').write_text(json.dumps(c))
 def test_refuses_old_short_reference(self):
  self.config(termination={'policy':'saturation','n_no_improvement':5})
  with self.assertRaisesRegex(ValueError,'full-budget'):F.validate(self.root,{'dev'})
 def test_refuses_reserved_problem_before_trajectory_read(self):
  self.config(problems=['reserved'])
  with self.assertRaisesRegex(ValueError,'allowed 30'):F.validate(self.root,{'dev'})
 def test_refuses_missing_trajectory(self):
  self.config()
  with self.assertRaisesRegex(ValueError,'Missing or extra'):F.validate(self.root,{'dev'})
 def test_refuses_early_terminal(self):
  self.config();p=self.root/'dev';p.mkdir();(p/'trajectory.jsonl').write_text(json.dumps({'record_type':'iteration','iteration':1})+'\n'+json.dumps({'record_type':'termination','termination_reason':'saturated(no_improvement_streak=5)'})+'\n')
  with self.assertRaisesRegex(ValueError,'Early/interrupted'):F.validate(self.root,{'dev'})
if __name__=='__main__':unittest.main()
