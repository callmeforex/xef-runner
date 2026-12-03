#!/usr/bin/env python3
"""Offline structural and fault-injection checks; never dispatches or deploys."""
import subprocess, tempfile, unittest
from pathlib import Path
import yaml
D=Path(__file__).resolve().parent/'.github/workflows'
def steps(name):
    doc=yaml.safe_load((D/name).read_text())
    return list(doc['jobs'].values())[0]['steps']
def step(ss, text):return next(x for x in ss if text in x.get('name',''))
class Tests(unittest.TestCase):
    def test_workflow_shell_blocks_parse(self):
        for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
            for st in steps(name):
                if 'run' not in st:continue
                with self.subTest(name=name,step=st.get('name')):
                    p=subprocess.run(['bash','-n'],input=st['run'],text=True,capture_output=True)
                    self.assertEqual(p.returncode,0,p.stderr)
    def test_predeploy_checks_and_verified_commit_order(self):
        for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
            ss=steps(name);deploy=ss.index(step(ss,'Deploy both sites'));guard=ss.index(step(ss,'Validate release baseline'))
            verify=next(i for i,x in enumerate(ss) if i>deploy and 'Verify' in x.get('name',''))
            commit=next(i for i,x in enumerate(ss) if i>verify and ('Commit updated' in x.get('name','') or 'Snapshot the refreshed' in x.get('name','')))
            self.assertLess(guard,deploy);self.assertLess(deploy,verify);self.assertLess(verify,commit)
            self.assertNotIn('always()',ss[commit].get('if',''))
            self.assertIn('git push origin HEAD:main',ss[commit]['run'])
            self.assertNotIn('rebase --autostash',ss[commit]['run'])
            self.assertIn('git rev-parse FETCH_HEAD',ss[guard]['run'])
            self.assertIn('tools/check-bias-audits.py',ss[guard]['run'])
        ss=steps('daily-cycles.yml');self.assertLess(ss.index(step(ss,'Pre-deploy report')),ss.index(step(ss,'Deploy both sites')))
    def test_refresh_ai_failures_cannot_be_swallowed(self):
        ss=steps('refresh-data.yml');p=step(ss,'AI preflight');b=step(ss,'Pairs — daily bias')
        self.assertFalse(p.get('continue-on-error',False));self.assertIn('exit 1',p['run']);self.assertFalse(b.get('continue-on-error',False))
        loc=step(ss,'Localize regenerated prose');self.assertFalse(loc.get('continue-on-error',False));self.assertIn('wait "$pid" || failed=1',loc['run'])
        self.assertFalse(any('Auto-dispatch' in x.get('name','') for x in ss))
    def test_gold_requires_eight_fresh_charts_and_no_auto_dispatch(self):
        ss=steps('live-charts.yml');pull=step(ss,'Pull XAUUSD');verify=step(ss,'Verify published gold charts')
        self.assertIn("r.get('failed')",pull['run']);self.assertIn('stamp < start',pull['run']);self.assertIn('expected != actual',verify['run'])
        self.assertFalse(any('Auto-dispatch' in x.get('name','') for x in ss))
    def test_push_error_fails_job(self):
        for name in ['daily-cycles.yml','refresh-data.yml','live-charts.yml']:
            ss=steps(name);st=next(x for x in ss if 'git push origin HEAD:main' in x.get('run',''))
            lines=st['run'].splitlines();line=next(x.strip() for x in lines if 'git push origin HEAD:main' in x)
            p=subprocess.run(['bash','-e','-c', 'git() { return 1; }; '+line],capture_output=True)
            self.assertNotEqual(p.returncode,0)
if __name__=='__main__':unittest.main(verbosity=2)
