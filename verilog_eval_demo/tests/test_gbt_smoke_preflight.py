"""Read-only smoke preflight checks: no tools, model server or model calls."""
import importlib.util,pathlib,unittest,copy
R=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('smoke_preflight',R/'work/live_gbt_controller/preflight.py');M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
class Environment(unittest.TestCase):
 def setUp(self):
  self.tools={'python':'3.11.15','iverilog':'Icarus Verilog version 13.0 (stable)','vvp':'Icarus Verilog runtime version 13.0 (stable)'}
  self.ollama={'model_present':True,'model':'qwen2.5-coder:7b','model_digest':M.MODEL_DIGEST,'ollama':'0.33.1'}
  self.harness={'model':'qwen2.5-coder:7b','num_predict':2048,'ollama_url':'http://localhost:11434/api/generate'}
 def problems(self):return M.environment_problems(self.tools,self.ollama,self.harness,M.MODEL_DIGEST)
 def test_accepts_pinned_environment_without_yosys(self):self.assertEqual(self.problems(),[])
 def test_refuses_wrong_digest(self):
  self.ollama['model_digest']='0'*64;self.assertIn('generator digest differs',self.problems())
 def test_refuses_missing_model(self):
  self.ollama['model_present']=False;self.assertIn('generator missing',self.problems())
 def test_refuses_wrong_generator(self):
  self.ollama['model']='other';self.assertIn('wrong generator name',self.problems())
 def test_refuses_wrong_tool(self):
  self.tools['iverilog']='Icarus Verilog version 12.0';self.assertIn('iverilog version differs',self.problems())
 def test_refuses_wrong_output_cap(self):
  self.harness['num_predict']=4096;self.assertIn('harness generator settings differ',self.problems())
 def test_refuses_remote_model_server(self):
  self.harness['ollama_url']='https://example.invalid';self.assertIn('generator server is not local',self.problems())
 def test_refuses_bad_commit_before_artifact_load(self):
  with self.assertRaisesRegex(ValueError,'full reviewed'):M.verify('short')
if __name__=='__main__':unittest.main()
