import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import package_validation as PV
class ValidationControlSelection(unittest.TestCase):
 def spec(self):return {'validation_candidates':[{'id':i,'expect':'wrong','code':i} for i in ('W1','W2','W3')]}
 def row(self,i,passed=False,count=2,formal=None):return {'id':i,'expect':'wrong','sampled_icarus_passed':passed,'sampled_mismatches':count,'formal_class':formal or PV.FG.F_COUNTEREXAMPLE}
 def test_formal_only_first_control_is_not_used_as_sampled_failure(self):
  self.assertEqual(PV.sampled_wrong_control(self.spec(),[self.row('W1',True,0),self.row('W2',True,0),self.row('W3')])['id'],'W3')
 def test_existing_first_control_unchanged(self):
  self.assertEqual(PV.sampled_wrong_control(self.spec(),[self.row('W1'),self.row('W2')])['id'],'W1')
 def test_compile_error_or_formally_unconfirmed_cannot_stand_in_for_functional_failure(self):
  with self.assertRaises(PV.TP.PackageError):PV.sampled_wrong_control(self.spec(),[self.row('W1',False,None),self.row('W2',False,3,'unknown')])
if __name__=='__main__':unittest.main()
