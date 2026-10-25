"""Deployment guard: a separate pinned checkout must preserve a live source checkout."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[2]/'nscc/prepare_collection_checkout.sh'

class PrepareCheckoutTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.source=self.root/'source';self.dest=self.root/'dest';self.bundle=self.root/'code.bundle'
        self.env=dict(os.environ,GIT_AUTHOR_NAME='Test',GIT_AUTHOR_EMAIL='test@example.invalid',GIT_COMMITTER_NAME='Test',GIT_COMMITTER_EMAIL='test@example.invalid')
        self.git('init','-q',str(self.source),cwd=self.root)
        (self.source/'code.txt').write_text('old\n');self.git('add','code.txt');self.git('commit','-qm','base')
        self.base=self.git('rev-parse','HEAD').stdout.strip()
        (self.source/'code.txt').write_text('new\n');self.git('commit','-qam','next');self.tip=self.git('rev-parse','HEAD').stdout.strip()
        self.git('branch','launch',self.tip);self.git('bundle','create',str(self.bundle),self.base+'..launch')
        self.git('checkout','-q','--detach',self.base)
        (self.source/'raw_result.txt').write_text('preserve me\n')

    def git(self,*args,cwd=None):
        return subprocess.run(['git',*args],cwd=cwd or self.source,env=self.env,text=True,capture_output=True,check=True)

    def run_script(self,expected=None):
        return subprocess.run(['bash',str(SCRIPT),str(self.source),str(self.dest),str(self.bundle),'launch',expected or self.tip,self.base],env=self.env,text=True,capture_output=True)

    def test_fast_forward_and_raw_results_preserved(self):
        r=self.run_script();self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.git('rev-parse','HEAD').stdout.strip(),self.base)
        self.assertEqual((self.source/'code.txt').read_text(),'old\n')
        self.assertEqual((self.source/'raw_result.txt').read_text(),'preserve me\n')
        self.assertEqual((self.dest/'code.txt').read_text(),'new\n')
        self.assertFalse((self.dest/'raw_result.txt').exists())

    def test_source_already_named_collection_run(self):
        self.git('checkout','-qb','collection-run',self.base)
        r=self.run_script();self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertEqual(self.git('symbolic-ref','--short','HEAD').stdout.strip(),'collection-run')
        self.assertEqual(self.git('rev-parse','HEAD').stdout.strip(),self.base)
        self.assertEqual((self.source/'raw_result.txt').read_text(),'preserve me\n')
        self.assertEqual((self.dest/'code.txt').read_text(),'new\n')
        self.assertFalse((self.dest/'raw_result.txt').exists())

    def test_existing_destination_refused(self):
        self.dest.mkdir();(self.dest/'keep').write_text('x')
        r=self.run_script();self.assertNotEqual(r.returncode,0);self.assertIn('destination already exists',r.stderr)
        self.assertEqual((self.dest/'keep').read_text(),'x')

    def test_wrong_tip_refused_before_clone(self):
        r=self.run_script('a'*40);self.assertNotEqual(r.returncode,0);self.assertIn('bundle tip',r.stderr);self.assertFalse(self.dest.exists())

    def test_dirty_source_refused_before_clone(self):
        (self.source/'code.txt').write_text('working change\n')
        r=self.run_script();self.assertNotEqual(r.returncode,0);self.assertIn('source tracked files changed',r.stderr);self.assertFalse(self.dest.exists())

    def test_wrong_source_base_refused(self):
        self.git('checkout','-q','--detach',self.tip)
        r=self.run_script();self.assertNotEqual(r.returncode,0);self.assertIn('pinned base',r.stderr);self.assertFalse(self.dest.exists())

if __name__=='__main__':unittest.main()
