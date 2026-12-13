import contextlib,hashlib,io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'benchmarks'))
import acceptance_schedule as schedule

class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.v=Path(self.temp.name)/'a/b/v2';self.r=self.v/'reports';self.r.mkdir(parents=True)
        self.protocol={'rotation':[['baseline4','candidate4','candidate16'],['candidate16','candidate4','baseline4']],'variants':['baseline4','candidate4','candidate16']}
        self.identity={'fixture_sha256':'frozen-fixture'};self.calls=[];self.before={}
        self.patch=patch.object(schedule,'measurement_identity',return_value=self.identity);self.patch.start()
        self.api=SimpleNamespace(V2=self.v,ROOT=self.v.parents[2])
    def tearDown(self):self.patch.stop();self.temp.cleanup()
    def write(self,p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v));return p
    def fixture(self,kind,repeat,*,cold=True):
        self.write(self.r/f'pipeline-{kind}-{repeat}.json',dict(kind=kind,repeat=repeat,fixture_sha256='frozen-fixture',successful_first_epoch_decisions=8203,complete_BO3=48,full_state_exact_restore=True,scientific_decision_credit=0,final_model_optimizer_digest='same-model',final_RNG_digest='same-RNG',before_update_rng_digest='same-start'))
        p=self.v/'artifacts'/f'{kind}-{repeat}'/'job'/'two-points-fixture';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('sealed independent recovery fixture')
        if cold:self.cold(kind,repeat)
    def cold(self,kind,repeat):
        self.write(self.r/f'cold-{kind}-{repeat}.json',{**{k:True for k in ('passed','fresh_process','full_actor_optimizer_RNG_digest_exact','two_complete_points')},'logp_max_abs':0.,'value_max_abs':0.})
    def legacy(self,prefix,kind,repeat,code=0):
        p=self.write(self.r/f'{prefix}-{kind}-{repeat}.json',{'returncode':code,'seconds':1})
        self.before[str(p.relative_to(self.v)).replace('\\','/')]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
        self.write(self.v/'repairs/SUPERVISOR_EXIT_RACE_01/before.json',{'files':self.before})
    def launch(self,command,**kw):
        kind=command[-3];repeat=int(command[-1]);mode='case' if '--case' in command else 'cold';self.calls.append((mode,kind,repeat))
        if mode=='case':self.fixture(kind,repeat,cold=False)
        else:self.cold(kind,repeat)
        value={'status':'terminal','returncode':0,'seconds':1,'context':kw['context']};self.write(Path(kw['receipt']),value);return value
    def run_schedule(self):
        with contextlib.redirect_stdout(io.StringIO()),patch('pilot_supervisor.run',side_effect=self.launch):schedule.run_sequence(self.api,self.protocol)
    def seed_six(self):
        for repeat,order in enumerate(self.protocol['rotation']):
            for kind in order:self.fixture(kind,repeat);self.legacy('worker',kind,repeat);self.legacy('cold-worker',kind,repeat)
    def test_six_successes_reused_and_changed_evidence_rejected(self):
        self.seed_six();self.run_schedule();self.run_schedule();self.assertEqual(self.calls,[])
        p=self.v/'artifacts/baseline4-0/job/two-points-fixture';p.write_text('corrupt')
        with self.assertRaisesRegex(ValueError,'evidence changed'):self.run_schedule()
    def test_four_cases_missing_cold_exit_and_two_comparisons_only(self):
        for kind,repeat in [('baseline4',0),('candidate4',0),('candidate16',0),('candidate16',1)]:
            self.fixture(kind,repeat);self.legacy('worker',kind,repeat)
            if repeat==0:self.legacy('cold-worker',kind,repeat)
        self.run_schedule()
        self.assertEqual(self.calls,[('cold','candidate16',1),('case','candidate4',1),('cold','candidate4',1),('case','baseline4',1),('cold','baseline4',1)])
        self.calls.clear();self.run_schedule();self.assertEqual(self.calls,[])
        # Crash after successful child, before sealing: reuse actual attempt
        # receipt and revalidate; do not launch the comparison a second time.
        (self.r/'accepted-cases/candidate4-1.json').unlink();self.run_schedule();self.assertEqual(self.calls,[])
    def test_unknown_or_failed_worker_is_not_retried(self):
        self.fixture('baseline4',0)
        with self.assertRaisesRegex(ValueError,'proven worker exit'):self.run_schedule()
        self.legacy('worker','baseline4',0,7)
        with self.assertRaisesRegex(ValueError,'proven worker exit'):self.run_schedule()
        self.assertEqual(self.calls,[])
    def test_resource_retry_needs_exact_failure_and_fresh_stable_headroom(self):
        receipt=self.write(self.r/'failed.json',{'returncode':1})
        trace=self.r/'failed.txt';trace.write_text('phase initial_recovery\nMemoryError: System RAM reserve')
        observations=self.write(self.r/'RAM.json',{'samples':[{'at':1000+i*10,'available_GiB':12} for i in range(6)]})
        m={'at':1051,'status':'resource_restored','kind':'zero_update_system_RAM_guard','optimizer_steps':0,'measurement_identity_sha256':'bound',
           'prior_receipt_sha256':schedule.digest(receipt),'observations_path':'reports/RAM.json','observations_sha256':schedule.digest(observations),
           'failure_trace_path':'reports/failed.txt','failure_trace_sha256':schedule.digest(trace)}
        self.write(self.r/'mitigations/baseline4-1.json',m)
        with patch('acceptance_schedule.time.time',return_value=1052),patch('psutil.virtual_memory',return_value=SimpleNamespace(available=12*2**30)):
            self.assertTrue(schedule.mitigated_retry(self.v,'baseline4',1,receipt,'bound'))
            with self.assertRaises(ValueError):schedule.mitigated_retry(self.v,'baseline4',1,receipt,'other')
        with patch('acceptance_schedule.time.time',return_value=1400):
            with self.assertRaisesRegex(ValueError,'stale'):schedule.mitigated_retry(self.v,'baseline4',1,receipt,'bound')
    def test_only_dispatch_may_differ_from_frozen_source(self):
        a=self.v/'old.py';b=self.v/'current.py';a.write_text('def main():\n    precision="fp32"\ndef run_sequence():\n    return 1\n')
        b.write_text(a.read_text().replace('return 1','return 2'));expected=schedule.digest(a)
        schedule.verify_dispatch_only_change(a,b,expected)
        b.write_text(b.read_text().replace('fp32','fp16'))
        with self.assertRaisesRegex(ValueError,'configuration changed'):schedule.verify_dispatch_only_change(a,b,expected)
        a.write_text('changed frozen original')
        with self.assertRaisesRegex(ValueError,'frozen workload source changed'):schedule.verify_dispatch_only_change(a,b,expected)
