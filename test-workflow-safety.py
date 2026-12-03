#!/usr/bin/env python3
"""Offline structural and Git fault-injection checks; never dispatches or deploys."""
import re,subprocess,tempfile,unittest
from pathlib import Path
import yaml
D=Path(__file__).resolve().parent/'.github/workflows'
def document(name):return yaml.safe_load((D/name).read_text())
def jobs(name):return document(name)['jobs']
def allsteps(name):return [x for job in jobs(name).values() for x in job['steps']]
def step(ss,text):return next(x for x in ss if text in x.get('name',''))
class Tests(unittest.TestCase):
 def test_workflow_shell_blocks_parse(self):
  for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
   for st in allsteps(name):
    if 'run' in st:
     with self.subTest(name=name,step=st.get('name')):
      p=subprocess.run(['bash','-n'],input=st['run'],text=True,capture_output=True);self.assertEqual(p.returncode,0,p.stderr)
      self.assertIsNone(re.search(r'\$\{\{\s*inputs\.',st['run']),f'{name} / {st.get("name")} interpolates workflow inputs directly in run:')
 def test_builds_do_not_hold_gold_release_lock(self):
  for name in ['daily-cycles.yml','refresh-data.yml']:
   d=document(name);self.assertNotEqual(d['concurrency']['group'],'xef-deploy')
   self.assertEqual(d['jobs']['release']['concurrency']['group'],'xef-deploy')
   self.assertTrue(d['jobs']['release']['needs'])
   bundle=step(allsteps(name),'Bundle successful build')['run'];self.assertIn(':(exclude)chartdata-master/chart-XAUUSD-*.json',bundle);self.assertIn(':(exclude)xau-elite-fonda/public/chartdata/chart-XAUUSD-*.json',bundle);self.assertIn(':(exclude)xau-elite-fonda2/public/chartdata/chart-XAUUSD-*.json',bundle)
   merge=step(d['jobs']['release']['steps'],'Merge build')['run'];self.assertIn('git apply --3way --index',merge);self.assertIn('exit 1',merge)
  self.assertEqual(document('daily-cycles.yml')['concurrency']['group'],document('refresh-data.yml')['concurrency']['group'])
  self.assertEqual(document('live-charts.yml')['concurrency']['group'],'xef-deploy')
 def test_predeploy_checks_and_verified_commit_order(self):
  for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
   ss=jobs(name)['release']['steps'] if name!='live-charts.yml' else allsteps(name)
   deploy=ss.index(step(ss,'Deploy both sites'));guard=ss.index(step(ss,'Validate release baseline'))
   verify=next(i for i,x in enumerate(ss) if i>deploy and 'Verify' in x.get('name',''))
   commit=next(i for i,x in enumerate(ss) if i>verify and ('Commit updated' in x.get('name','') or 'Snapshot the refreshed' in x.get('name','')))
   self.assertLess(guard,deploy);self.assertLess(deploy,verify);self.assertLess(verify,commit)
   self.assertNotIn('always()',ss[commit].get('if',''));self.assertIn('git push origin HEAD:main',ss[commit]['run']);self.assertNotIn('rebase --autostash',ss[commit]['run']);self.assertIn('git rev-parse FETCH_HEAD',ss[guard]['run']);self.assertIn('tools/check-bias-audits.py',ss[guard]['run'])
  ss=allsteps('daily-cycles.yml');self.assertLess(ss.index(step(ss,'Pre-deploy report')),ss.index(step(ss,'Upload validated build artifact')))
 def test_refresh_ai_failures_cannot_be_swallowed(self):
  ss=allsteps('refresh-data.yml');p=step(ss,'AI preflight');b=step(ss,'Pairs — daily bias');self.assertFalse(p.get('continue-on-error',False));self.assertIn('exit 1',p['run']);self.assertFalse(b.get('continue-on-error',False));loc=step(ss,'Localize regenerated prose');self.assertFalse(loc.get('continue-on-error',False));self.assertIn('wait "$pid" || failed=1',loc['run'])
 def test_gold_requires_eight_fresh_charts(self):
  ss=allsteps('live-charts.yml');pull=step(ss,'Pull XAUUSD');verify=step(ss,'Verify published gold charts');self.assertIn("r.get('failed')",pull['run']);self.assertIn('stamp < start',pull['run']);self.assertIn('expected != actual',verify['run'])
 def test_push_error_fails_job(self):
  for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
   st=next(x for x in allsteps(name) if 'git push origin HEAD:main' in x.get('run',''));line=next(x.strip() for x in st['run'].splitlines() if 'git push origin HEAD:main' in x);p=subprocess.run(['bash','-e','-c','git() { return 1; }; '+line],capture_output=True);self.assertNotEqual(p.returncode,0)
 def test_git_3way_preserves_live_chart_and_blocks_conflict(self):
  with tempfile.TemporaryDirectory() as t:
   def git(*args,ok=True):
    p=subprocess.run(['git',*args],cwd=t,capture_output=True,text=True)
    if ok:self.assertEqual(p.returncode,0,p.stderr)
    return p
   git('init','-q');git('config','user.name','test');git('config','user.email','test@example.invalid')
   root=Path(t);(root/'chart').write_text('old chart\n');(root/'desk').write_text('old desk\n');git('add','.');git('commit','-qm','base');base=git('rev-parse','HEAD').stdout.strip()
   (root/'desk').write_text('fresh desk\n');git('add','desk');patch=git('diff','--cached','--binary','--full-index').stdout;git('reset','--hard','-q',base)
   (root/'chart').write_text('live chart\n');git('add','chart');git('commit','-qm','live chart');p=subprocess.run(['git','apply','--3way','--index'],cwd=t,input=patch,text=True,capture_output=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual((root/'chart').read_text(),'live chart\n');self.assertEqual((root/'desk').read_text(),'fresh desk\n')
   git('reset','--hard','-q','HEAD');(root/'desk').write_text('concurrent other desk\n');git('add','desk');git('commit','-qm','other desk');p=subprocess.run(['git','apply','--3way','--index'],cwd=t,input=patch,text=True,capture_output=True);self.assertNotEqual(p.returncode,0)
if __name__=='__main__':unittest.main(verbosity=2)
