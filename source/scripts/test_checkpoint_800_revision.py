"""Small deterministic clock/config/packet tests; no Torch/model/server jobs."""
from pathlib import Path
import ast,copy,importlib,io,json,subprocess,sys,tempfile,types,unittest,zipfile
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.framework_v2_checkpoint_cadence import Cadence,assess_gap,assess_runtime_gap,bind_runtime_config,load_profile,validate_runtime_config
OUT=ROOT/'research/autonomy/engineering/framework-v2-checkpoint-800-20261030'
class CadenceTests(unittest.TestCase):
    def setUp(self):self.now=[0.];self.c=Cadence(clock=lambda:self.now[0])
    def test_initial_anchor_is_first_completed_commit(self):
        self.now[0]=100;self.assertTrue(self.c.must_checkpoint());self.assertIsNone(self.c.committed()['reliable_commit_gap_seconds'])
        self.now[0]=839.999;self.assertFalse(self.c.must_checkpoint())
        self.now[0]=840;self.assertTrue(self.c.must_checkpoint())
    def test_800_inclusive_and_600_literal_compatibility(self):
        self.c.committed();self.now[0]=800;r=self.c.committed()
        self.assertTrue(r['within_maximum_gap']);self.assertFalse(r['within_600_seconds'])
        self.now[0]=1600.001;self.assertFalse(self.c.committed()['within_maximum_gap'])
    def test_trigger_leaves_commit_time(self):
        self.c.committed();self.now[0]=740
        def save():self.now[0]+=22;return 'durable index completed'
        r=self.c.before_operation(save);self.assertEqual(r['reliable_commit_gap_seconds'],762)
        self.assertTrue(r['within_maximum_gap']);self.assertEqual(self.c.last,762)
    def test_exactly_800_including_write(self):
        self.c.committed();self.now[0]=740
        self.assertTrue(self.c.run_checkpoint(lambda:self.now.__setitem__(0,800))['within_maximum_gap'])
    def test_failed_save_does_not_advance_reliable_clock(self):
        self.c.committed();self.now[0]=740
        with self.assertRaises(RuntimeError):self.c.run_checkpoint(lambda:(_ for _ in ()).throw(RuntimeError('not durable')))
        self.assertEqual(self.c.last,0);self.assertTrue(self.c.must_checkpoint())
    def test_operation_budget_checked_before_work(self):
        self.c.committed();self.now[0]=650;self.assertEqual(self.c.decision(100),'checkpoint_before_operation')
        self.c.before_operation(lambda:None,next_operation_seconds=100);self.assertEqual(self.c.last,650)
        with self.assertRaises(ValueError):self.c.before_operation(lambda:None,next_operation_seconds=741)
        self.assertEqual(self.c.decision(740),'continue')
    def test_slow_observed_commit_increases_reserve(self):
        self.c.run_checkpoint(lambda:self.now.__setitem__(0,100));self.now[0]=800
        self.assertTrue(self.c.must_checkpoint())  # 700 elapsed + observed 100 commit budget
    def test_invalid_clock_and_timing_values(self):
        for v in (True,-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):assess_gap(v)
        self.c.committed();self.now[0]=-1
        with self.assertRaises(ValueError):self.c.must_checkpoint()
    def test_effective_file_binder_and_runtime_factory(self):
        old=read_json(ROOT/'research/autonomy/engineering/framework-v2-server-20261029/performance-candidate4-0.config.json')
        config=bind_runtime_config(ROOT,old);self.assertNotIn('checkpoint_cadence',old['framework_v2_acceptance'])
        self.assertEqual(validate_runtime_config(ROOT,config),load_profile(ROOT))
        c=Cadence.from_runtime_config(config);self.assertEqual((c.maximum,c.reserve),(800,60))
        bad=copy.deepcopy(config);bad['framework_v2_acceptance']['checkpoint_cadence']['trigger_after_seconds']=800
        with self.assertRaises(ValueError):validate_runtime_config(ROOT,bad)
    def test_frozen_legacy_result_stays_600(self):
        self.assertFalse(assess_runtime_gap({},738.361)['within_maximum_gap'])
        config=read_json(OUT/'prospective-runtime.config.json')
        r=assess_runtime_gap(config,738.361);self.assertTrue(r['within_maximum_gap']);self.assertFalse(r['within_600_seconds'])
    def test_real_collector_reads_runtime_configuration(self):
        source=(ROOT/'scripts/collect_framework_v2_performance.py').read_text(encoding='utf-8')
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Subscript)
            and ast.unparse(n.targets[0])=="record['reliable_commit_gap_assessment']")
        env=dict(record={},assess_runtime_gap=assess_runtime_gap,c=read_json(OUT/'prospective-runtime.config.json'),warm={'maximum_reliable_commit_gap_seconds':738.361})
        exec(compile(ast.Module(body=[node],type_ignores=[]),'real-collector-assessment','exec'),env)
        self.assertTrue(env['record']['reliable_commit_gap_assessment']['within_maximum_gap'])
    def test_exact_packet_overrides_only_forward_cadence(self):
        source=(ROOT/'ptcg_lab/server_trial.py').read_text(encoding='utf-8')
        nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in ('remote_source_files','trial_source_files')]
        env=dict(__name__='ptcg_lab.checkpoint800_packet',__package__='ptcg_lab',Path=Path,read_json=read_json,sha256=sha256)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),'actual-runtime-packet','exec'),env)
        fake=types.ModuleType('ptcg_lab.framework_v2_scope');fake.admit=lambda *a:True
        config=read_json(OUT/'prospective-runtime.config.json')
        with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':fake}):files=env['trial_source_files'](ROOT,ROOT,config)
        self.assertIn(b'framework_v2_checkpoint_cadence import Cadence',files['ptcg_lab/fo_v2/cadence.py'])
        for name,data in files.items():compile(data,name,'exec')
        # Import only the new cadence through its exact packaged compatibility path.
        with tempfile.TemporaryDirectory(dir=OUT) as directory:
            z=Path(directory)/'cadence.zip'
            with zipfile.ZipFile(z,'w') as archive:
                for name in ('ptcg_lab/__init__.py','ptcg_lab/io.py','ptcg_lab/fo_v2/__init__.py','ptcg_lab/fo_v2/cadence.py','ptcg_lab/framework_v2_checkpoint_cadence.py'):archive.writestr(name,files[name])
            code="import sys,json;sys.path[:]=[sys.argv[1]]+sys.path;from ptcg_lab.fo_v2.cadence import Cadence;c=Cadence.from_runtime_config(json.loads(sys.argv[2]));assert (c.maximum,c.reserve)==(800,60);print('800/60')"
            result=subprocess.run([sys.executable,'-B','-c',code,str(z),json.dumps(config)],cwd=directory,capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)
        legacy=copy.deepcopy(config);legacy['framework_v2_acceptance'].pop('checkpoint_cadence')
        with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':fake}):old=env['trial_source_files'](ROOT,ROOT,legacy)
        self.assertIn(b'maximum_gap=600',old['ptcg_lab/fo_v2/cadence.py'])
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(CadenceTests))
    atomic_json(OUT/'targeted-tests.json',dict(at=utcnow(),tests_run=result.testsRun,passed=result.wasSuccessful(),
        failures=len(result.failures),errors=len(result.errors),model_tests_or_server_jobs_run=0,maximum_seconds=800,trigger_seconds=740,
        test_source_sha256=sha256(Path(__file__)),runtime_source_sha256=sha256(ROOT/'ptcg_lab/framework_v2_checkpoint_cadence.py')))
    raise SystemExit(0 if result.wasSuccessful() else 1)
