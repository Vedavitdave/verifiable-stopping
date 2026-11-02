"""Read-only smoke preflight checks: no tools, model server or model calls."""
import importlib.util,pathlib,unittest,copy,tempfile,subprocess,os
R=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('smoke_preflight',R/'work/live_gbt_controller/preflight.py');M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
class Environment(unittest.TestCase):
 def setUp(self):
  self.tools={'python':'3.13.0','iverilog':'Icarus Verilog version 13.0 (stable)','vvp':'Icarus Verilog runtime version 13.0 (stable)'}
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
 def test_refuses_old_python_runtime(self):
  self.tools['python']='3.11.15';self.assertIn('python version differs',self.problems())
 def test_refuses_wrong_tool(self):
  self.tools['iverilog']='Icarus Verilog version 12.0';self.assertIn('iverilog version differs',self.problems())
 def test_refuses_wrong_output_cap(self):
  self.harness['num_predict']=4096;self.assertIn('harness generator settings differ',self.problems())
 def test_refuses_remote_model_server(self):
  self.harness['ollama_url']='https://example.invalid';self.assertIn('generator server is not local',self.problems())
 def test_refuses_bad_commit_before_artifact_load(self):
  with self.assertRaisesRegex(ValueError,'full reviewed'):M.verify('short')
class InstallScript(unittest.TestCase):
 def test_requires_explicit_install_flag_before_ssh(self):
  r=subprocess.run(['bash',str(R/'deploy/live_gbt/create_nscc_runtime.sh')],capture_output=True,text=True)
  self.assertEqual(r.returncode,2);self.assertIn('Use --install',r.stderr)
 def test_generated_remote_script_uses_new_prefix_and_exact_pins(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);capture=root/'remote.sh';stub=root/'ssh'
   stub.write_text('#!/bin/sh\ncat > "$CAPTURE_REMOTE_SCRIPT"\n');stub.chmod(0o755)
   env=dict(os.environ,PATH=str(root)+os.pathsep+os.environ['PATH'],CAPTURE_REMOTE_SCRIPT=str(capture))
   subprocess.run(['bash',str(R/'deploy/live_gbt/create_nscc_runtime.sh'),'--install'],env=env,check=True)
   script=capture.read_text();subprocess.run(['bash','-n',str(capture)],check=True)
   self.assertIn('runtime="$HOME/.conda/envs/ureca-gbt-smoke-20261102"',script)
   self.assertIn('--prefix "$runtime"',script);self.assertIn('python=3.13',script)
   self.assertIn('--only-binary=:all:',script);self.assertNotIn('qsub',script);self.assertNotIn('ollama serve',script)
   self.assertIn((R/'work/live_gbt_controller/requirements-runtime.txt').read_text(),script)
   self.assertNotIn('conda activate vlsi',script)

if __name__=='__main__':unittest.main()
