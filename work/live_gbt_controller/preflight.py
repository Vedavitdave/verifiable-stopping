"""Read-only checks for the reviewed live GBT smoke job; never invokes the LLM."""
from pathlib import Path
import argparse,importlib.metadata,json,os,re,sys
R=Path(__file__).resolve().parents[2]
VERSIONS={'scikit-learn': '1.9.1', 'numpy': '2.5.4', 'scipy': '1.18.1', 'joblib': '1.6.0', 'narwhals': '2.27.1', 'threadpoolctl': '3.7.0', 'cloudpickle': '3.1.2'}
MODEL_DIGEST='dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364'
def versions():
 got={}
 for name in VERSIONS:
  try:got[name]=importlib.metadata.version(name)
  except importlib.metadata.PackageNotFoundError:got[name]=None
 return {'expected':VERSIONS,'actual':got,'matches':got==VERSIONS}
def environment_problems(tools,ollama,harness,digest):
 problems=[]
 for name,want in {'python':'3.13.','iverilog':'Icarus Verilog version 13.0','vvp':'Icarus Verilog runtime version 13.0'}.items():
  if not str(tools.get(name) or '').startswith(want):problems.append(name+' version differs')
 if not ollama.get('model_present'):problems.append('generator missing')
 if ollama.get('model')!='qwen2.5-coder:7b':problems.append('wrong generator name')
 if ollama.get('model_digest')!=digest or digest!=MODEL_DIGEST:problems.append('generator digest differs')
 if ollama.get('ollama')!='0.33.1':problems.append('Ollama version differs')
 if harness.get('model')!='qwen2.5-coder:7b' or harness.get('num_predict')!=2048:problems.append('harness generator settings differ')
 if not str(harness.get('ollama_url') or '').startswith(('http://localhost:11434','http://127.0.0.1:11434')):problems.append('generator server is not local')
 return problems

def verify(expected,with_tools_model=False):
 if not re.fullmatch('[0-9a-f]{40}',expected or ''):raise ValueError('full reviewed EXPECTED_COMMIT required')
 deps=versions()
 if not deps['matches']:raise ValueError('GBT runtime versions differ: '+json.dumps(deps))
 sys.path.insert(0,str(R/'verilog_eval_demo'))
 import pilot_batch as P
 from ace import gbt_live as G
 controller=G.GbtStopping()
 P.import_batch_modules()
 files=P.loaded_project_files()+['nscc/run_ace_gbt_smoke.pbs','work/live_gbt_controller/smoke_tasks.json',G.PINNED['candidate_json'],G.PINNED['model']]
 code=P.code_integrity(expected,root=R,files=files)
 if P._git(R,'status','--porcelain','--untracked-files=no').strip():raise ValueError('tracked checkout is dirty')
 # The replay adapter and smoke-checker directories can also shadow imports.
 for flag in (('--others','--exclude-standard'),('--others','--ignored','--exclude-standard')):
  paths=P._git(R,'ls-files',*flag,'--','work/benchmark_bridge','work/benchmark_bridge_text','work/text_input_comparison','work/live_gbt_controller').splitlines()
  stray=[p for p in paths if p.endswith(P.CODE_SUFFIXES) and '__pycache__/' not in p]
  if stray:raise ValueError('untracked runtime code: '+str(stray))
 report={'dependencies':deps,'code':code,'controller':controller.config()}
 if with_tools_model:
  digest=os.environ.get('EXPECT_MODEL_DIGEST')
  if digest!=MODEL_DIGEST:raise ValueError('EXPECT_MODEL_DIGEST differs from pinned generator')
  # This default testbench path uses Icarus only; Yosys is not required or invoked.
  tools={'python':P.platform.python_version(),'iverilog':P._first_line(['iverilog','-V']),'vvp':P._first_line(['vvp','-V'])}
  ollama,harness=P.ollama_state(),P.harness_settings()
  problems=environment_problems(tools,ollama,harness,digest)
  if problems:raise ValueError('tool/model preflight: '+str(problems))
  report.update(tools=tools,ollama=ollama,harness=harness)
 return report
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--dependencies-only',action='store_true');ap.add_argument('--with-tools-model',action='store_true');args=ap.parse_args()
 if args.dependencies_only:
  result=versions();print(json.dumps(result,indent=2));return 0 if result['matches'] else 2
 print(json.dumps(verify(os.environ.get('EXPECTED_COMMIT'),args.with_tools_model),indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
