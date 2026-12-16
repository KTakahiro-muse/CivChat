"""Opt-in branch preparation; never mutate the bundled year-zero source."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import run
import evolution
import development_cycle as cycle


class RunPreparation(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr,evolution,'ROOT',evolution.ROOT)

    def cli(self,*args,ok=True):
        p=subprocess.run([sys.executable,str(run.BASE/'run.py'),*map(str,args)],
                         cwd=run.BASE,capture_output=True,text=True)
        if ok:
            self.assertEqual(p.returncode,0,p.stderr)
        else:
            self.assertNotEqual(p.returncode,0)
        return p

    def test_prepared_year_zero_is_durable_and_review_off(self):
        source=run.save_dir('year0')
        marker=(source/'LATEST').read_bytes()
        initial,_=run.load(source)
        with tempfile.TemporaryDirectory() as tmp:
            branch=Path(tmp)/'branch'
            result=self.cli('advance','--start','year0','--out',branch,
                            '--years','2','--phase','on','--annual-review','off',
                            '--prepare-only','--legacy-run','--experimental')
            stop=json.loads(result.stdout.splitlines()[-1])
            self.assertEqual((stop['gate'],stop['period'],stop['target']),('prepared',0,8))
            w,p=run.load(branch)
            self.assertEqual(w['period'],0)
            self.assertEqual(w['event_seq'],initial['event_seq'])
            self.assertEqual(w['actors'],initial['actors'])
            self.assertEqual(cycle.phase(w),'on')
            self.assertFalse(w['development_cycle']['require_review'])
            self.assertEqual(json.loads((branch/'plan.json').read_text()),dict(
                start=0,target=8,segments=[dict(end=8,phase='on')]))
            # Turning off review does not turn off ordinary yearly evolution.
            w['period']=4
            self.assertFalse(cycle.due(w))
            self.assertEqual(cycle.phase(w),'on')
            before=(branch/'LATEST').read_bytes()
            self.cli('advance','--run',branch,'--annual-review','on',ok=False)
            self.assertEqual((branch/'LATEST').read_bytes(),before)
        self.assertEqual((source/'LATEST').read_bytes(),marker)

    def test_experimental_flags_persist_and_zero_contagion_removes_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'branch'
            result=self.cli('advance','--start','year0','--out',root,
                            '--prepare-only','--annual-review','off','--experimental',
                            '--sf-off','--affect-contagion','0.1','--stable-event-identity',
                            '--artifact-dependencies','--ordinary-credit-term','12','--checkpoint-each-year')
            reported=json.loads(result.stdout.splitlines()[-2])
            self.assertFalse(reported['sf_enabled'])
            self.assertEqual(reported['affect_contagion']['rate'],.1)
            w,p=run.load(root)
            self.assertFalse(w['sf_enabled'])
            self.assertEqual(w['affect_contagion']['rate'],.1)
            self.assertEqual(w['event_identity_version'],1)
            self.assertEqual(w['artifact_dependency_version'],1)
            self.assertEqual(w['ordinary_credit_term'],12)
            self.assertTrue(reported['plan']['checkpoint_each_year'])
            child=Path(tmp)/'control'
            self.cli('advance','--run',root,'--out',child,'--prepare-only','--experimental',
                     '--affect-contagion','0')
            w,p=run.load(child)
            self.assertFalse(w['sf_enabled'])
            self.assertNotIn('affect_contagion',w)
            w,p=run.load(root)
            self.assertEqual(w['affect_contagion']['rate'],.1)

    def test_new_world_defaults_and_legacy_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            new,old=Path(tmp)/'new',Path(tmp)/'old'
            self.cli('advance','--start','year0','--out',new,'--prepare-only','--experimental')
            self.cli('advance','--start','year0','--out',old,'--prepare-only','--legacy-run','--experimental')
            w,_=run.load(new);o,_=run.load(old)
            self.assertTrue(w.get('warmup'))
            self.assertTrue(w.get('artifact_dependency_version'))
            self.assertTrue(w.get('event_identity_version'))
            self.assertTrue(w.get('interaction_metrics_version'));self.assertFalse(o.get('interaction_metrics_version'))
            for k in ('naming_rules','init_v2','pop_tracked','food_pressure','minor_mortality','no_adult_replenish'):
                self.assertTrue(w.get(k),k);self.assertFalse(o.get(k),k)
            self.assertTrue(w.get('universal_travel'));self.assertFalse(o.get('universal_travel'))
            self.assertFalse(o.get('warmup'))
            self.assertFalse(o.get('artifact_dependency_version'))

    def test_isolated_flags_require_experimental(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'branch'
            res=self.cli('advance','--start','year0','--out',dest,'--prepare-only',ok=False)
            self.assertIn('require --experimental',res.stderr)
            self.assertFalse(dest.exists())
            res=self.cli('advance','--start','year0','--out',dest,'--prepare-only',
                         '--demographic-cohorts',ok=False)
            self.assertIn('--demographic-cohorts',res.stderr)
            self.assertFalse(dest.exists())

    def test_mortality_and_warmup_remain_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'branch'
            res=self.cli('advance','--start','year0','--out',dest,'--prepare-only','--experimental',
                         '--warmup','1','--mortality-law','fixed:60',ok=False)
            self.assertIn('law experiments and warmup must be separate branches',res.stderr)
            self.assertFalse(dest.exists())


if __name__=='__main__':unittest.main()
