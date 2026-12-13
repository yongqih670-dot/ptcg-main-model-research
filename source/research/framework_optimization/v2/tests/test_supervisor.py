import json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import psutil
V2=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(V2/'benchmarks'))
import pilot_supervisor as supervisor
from acceptance_schedule import terminal,verify_result

class SupervisorTests(unittest.TestCase):
    def fake(self,pid=22,created=3):
        p=Mock();p.pid=pid;p.create_time.return_value=created;p.children.return_value=[];p.is_running.return_value=True
        p.memory_info.return_value=SimpleNamespace(rss=10);p.io_counters.return_value=SimpleNamespace(read_bytes=5,write_bytes=7);return p
    def test_exit_before_identity_sample(self):
        p=self.fake();p.create_time.side_effect=psutil.NoSuchProcess(p.pid)
        with self.assertRaises(psutil.NoSuchProcess):supervisor.sample_family(p,3,{22:3},Mock())
    def test_exit_during_children_enumeration(self):
        p=self.fake();p.children.side_effect=psutil.NoSuchProcess(p.pid)
        with self.assertRaises(psutil.NoSuchProcess):supervisor.sample_family(p,3,{22:3},Mock())
    def test_descendant_exit_is_optional_sample(self):
        p=self.fake();d=self.fake(24);d.memory_info.side_effect=psutil.NoSuchProcess(24);p.children.return_value=[d]
        self.assertEqual(supervisor.sample_family(p,3,{22:3,24:3},Mock()),(10,[5,7]))
    def test_reused_root_and_descendant_are_not_swallowed(self):
        p=self.fake(created=4)
        with self.assertRaisesRegex(RuntimeError,'identity'):supervisor.sample_family(p,3,{22:3},Mock())
        p=self.fake();p.children.return_value=[self.fake(24,4)]
        with self.assertRaisesRegex(RuntimeError,'reused'):supervisor.sample_family(p,3,{22:3,24:3},Mock())
    def actual(self,code,race=False):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory)
            context=patch.object(supervisor,'sample_family',side_effect=psutil.NoSuchProcess(0)) if race else patch.object(supervisor,'sample_family',wraps=supervisor.sample_family)
            with context:
                r=supervisor.run([sys.executable,'-B','-c',f'import time,sys; print("evidence",flush=True); time.sleep(.05);sys.exit({code})'],cwd=d,console=d/'out',receipt=d/'receipt',progress=d/'progress',stop_file=d/'STOP')
            self.assertEqual(r['returncode'],code);self.assertEqual(r['exitcode_source'],'Popen.wait');self.assertEqual(r['status'],'terminal');self.assertIn('evidence',(d/'out').read_text())
            self.assertEqual(terminal(d/'receipt'),code==0)
    def test_real_zero_exit_during_sampling(self):self.actual(0,True)
    def test_real_nonzero_exit_during_sampling(self):self.actual(7,True)
    def test_real_normal_exit(self):self.actual(0)
    def test_exit_before_psutil_process_construction_keeps_wait_code(self):
        with patch.object(supervisor.psutil,'Process',side_effect=psutil.NoSuchProcess(0)):self.actual(7)
    @unittest.skipUnless(sys.platform=='win32','Windows handle assignment boundary')
    def test_exit_before_job_assignment_is_not_monitor_failure(self):
        child=SimpleNamespace(_handle=1,poll=lambda:7);job=SimpleNamespace(handle=1,kernel=SimpleNamespace(AssignProcessToJobObject=lambda *a:False))
        self.assertFalse(supervisor.bind_job(child,job))
        child.poll=lambda:None
        with self.assertRaises(OSError):supervisor.bind_job(child,job)
    def test_result_file_alone_cannot_prove_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'receipt';self.assertFalse(terminal(p))
            for v in ({'status':'running','returncode':0},{'status':'monitor_error','returncode':0},{'returncode':None},{'returncode':5},{'returncode':0,'no_progress_stop':True}):
                p.write_text(json.dumps(v));self.assertFalse(terminal(p))
    def test_gate_thresholds_unchanged(self):
        r={'successful_first_epoch_decisions':8203,'complete_BO3':48,'full_state_exact_restore':True,'scientific_decision_credit':0}
        c={k:True for k in ('passed','fresh_process','full_actor_optimizer_RNG_digest_exact','two_complete_points')};c.update(logp_max_abs=0.,value_max_abs=0.)
        verify_result(r,c)
        c['logp_max_abs']=.00010001
        with self.assertRaises(ValueError):verify_result(r,c)
