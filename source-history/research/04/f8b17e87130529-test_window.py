"""Real direct children plus injected monotonic budget exhaustion; no CUDA."""
import gzip,json,os,pathlib,subprocess,sys,tempfile,time,unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from window_sensor import Audit,CaptureFailure,capture,run_query,metrics
from monitor_session import run_session
R=pathlib.Path(__file__).resolve().parent
XML='<nvidia_smi_log><driver_version>615.71.09</driver_version><gpu><uuid>GPU-00000000-0000-0000-0000-12b9377cbe7e</uuid><product_name>NVIDIA GeForce RTX 4090 D</product_name><fb_memory_usage><total>49140 MiB</total><free>49000 MiB</free></fb_memory_usage><processes></processes></gpu></nvidia_smi_log>'
def command(body):return [sys.executable,'-I','-B','-c',body]
def good(delay=0):return command('import time;time.sleep('+str(delay)+');print('+repr(XML)+')')
class WindowTests(unittest.TestCase):
    def run_capture(self,factory,seconds=5,**kw):
        audit=Audit();value=capture(time.monotonic()+seconds,'owned.service',audit,factory,**kw)
        return value,audit.records
    def test_real_slow_query_timeout_then_one_fresh_resampling(self):
        s,rows=self.run_capture(lambda attempt:good(2.2) if attempt==0 else good())
        q=[r for r in rows if r['event']=='query']
        self.assertEqual(len(q),2);self.assertTrue(q[0]['timed_out']);self.assertTrue(q[0]['reaped'])
        self.assertEqual(q[0]['parser_result'],'NOT_RUN');self.assertTrue(s['fresh_resampling'])
        self.assertGreater(s['unknown_intervals'][0]['end_mono']-s['unknown_intervals'][0]['start_mono'],2)
        self.assertLess(s['completed_mono'],q[0]['deadline_mono'])
    def test_original_window_exhaustion_no_query(self):
        with self.assertRaises(CaptureFailure) as c:self.run_capture(lambda _:self.fail('No query may start'),seconds=.1)
        self.assertEqual(len(c.exception.records),0)
    def test_consecutive_timeouts_no_third_attempt(self):
        audit=Audit()
        with self.assertRaises(CaptureFailure) as c:capture(time.monotonic()+5,'owned',audit,lambda _:good(20))
        self.assertEqual(len(c.exception.records),2)
        self.assertTrue(all(r['reaped'] and r['readers_joined'] for r in c.exception.records))
        self.assertTrue(all(r['timed_out'] for r in c.exception.records))
    def test_real_hung_child_killed_and_reaped(self):
        q=run_query(command('import time;time.sleep(60)'),.12,time.monotonic()+2)
        self.assertTrue(q['timed_out'] and q['reaped'] and q['readers_joined'])
        self.assertIsNotNone(q['returncode']);self.assertLess(q['elapsed_seconds'],.6)
    def test_partial_timeout_output_preserved_never_parsed(self):
        audit=Audit()
        factory=lambda _:command('import time;print("<nvidia_smi_log>",flush=True);time.sleep(60)')
        with self.assertRaises(CaptureFailure) as c:capture(time.monotonic()+1,'owned',audit,factory)
        r=c.exception.records[0];self.assertIn('<nvidia_smi_log>',r['stdout']);self.assertEqual(r['parser_result'],'NOT_RUN')
        self.assertTrue(r['timed_out']);self.assertTrue(r['reaped'])
    def test_nonzero_output_is_not_success_no_resampling(self):
        audit=Audit()
        with self.assertRaises(CaptureFailure) as c:capture(time.monotonic()+5,'owned',audit,lambda _:command('import sys;print('+repr(XML)+');print("driver error",file=sys.stderr);sys.exit(7)'))
        self.assertEqual(len(c.exception.records),1);self.assertEqual(c.exception.records[0]['returncode'],7)
        self.assertIn('driver error',c.exception.records[0]['stderr'])
    def test_malformed_xml_fails_without_resampling(self):
        with self.assertRaises(CaptureFailure) as c:self.run_capture(lambda _:command('print("<nvidia_smi_log>")'))
        self.assertEqual(len(c.exception.records),1);self.assertTrue(c.exception.records[0]['parser_result'].startswith('FAIL'))
    def test_foreign_or_changed_gpu_identity_fails(self):
        altered=XML.replace('GPU-66a0','GPU-xxxx')
        with self.assertRaises(CaptureFailure):self.run_capture(lambda _:command('print('+repr(altered)+')'))
    def test_changed_process_birth_fails(self):
        xml=XML.replace('<processes></processes>','<processes><process_info><pid>123</pid><type>C</type><used_memory>1 MiB</used_memory></process_info></processes>')
        count=[0]
        def identity(pid):
            count[0]+=1;return {'uid':1005,'start_ticks':count[0],'cgroup':'0::/owned.service'}
        with self.assertRaises(CaptureFailure) as c:self.run_capture(lambda _:command('print('+repr(xml)+')'),identity=identity)
        self.assertIn('birth/cgroup changed',str(c.exception));self.assertEqual(len(c.exception.records),1)
    def test_foreign_process_not_imputed_zero(self):
        xml=XML.replace('<processes></processes>','<processes><process_info><pid>123</pid><type>G</type><used_memory>1 MiB</used_memory></process_info></processes>')
        with self.assertRaises(CaptureFailure):self.run_capture(lambda _:command('print('+repr(xml)+')'),identity=lambda _:{'uid':1005,'start_ticks':10,'cgroup':'0::/other.service'})
    def test_output_bounded_and_overflow_fails(self):
        q=run_query(command('import sys;sys.stdout.write("x"*1000000);sys.stdout.flush()'),1,time.monotonic()+3)
        self.assertLessEqual(len(q['stdout']),256*1024);self.assertTrue(q['stdout_truncated']);self.assertTrue(q['reaped'])
    def test_primary_and_recording_failure_both_retained(self):
        audit=Audit(max_bytes=1)
        with self.assertRaises(CaptureFailure) as c:capture(time.monotonic()+1,'owned',audit,lambda _:good(20))
        self.assertIn('Query timeout',c.exception.primary);self.assertIn('Diagnostic memory limit',c.exception.secondary[0])
    def test_parser_identity_time_counts_inside_window(self):
        import window_sensor
        original=window_sensor.parse_xml
        def slow(*args):time.sleep(.8);return original(*args)
        with patch('window_sensor.parse_xml',slow):
            with self.assertRaises(CaptureFailure):self.run_capture(lambda _:good(),seconds=.9)
    def test_unknown_time_is_deducted_and_end_bracket_required(self):
        s=[{'observed_mono':0,'completed_mono':.1,'fresh_resampling':False},{'observed_mono':100,'completed_mono':100.1,'fresh_resampling':False}]
        m=metrics(s,[{'start_mono':20,'end_mono':23}],1,99)
        self.assertAlmostEqual(m['coverage'],1-3/98)
        self.assertEqual(metrics(s,[],1,101)['coverage'],0)
        with self.assertRaises(ValueError):metrics(list(reversed(s)),[],1,99)
    def test_live_monitor_failure_stops_and_reaps_owned_worker(self):
        calls=[0]
        def factory(_):
            calls[0]+=1
            return good() if calls[0]==1 else command('import sys;sys.exit(8)')
        tmp=R/'reports'/('live-failure-fixture-'+str(time.time_ns()))
        result=run_session(command('import time;time.sleep(30)'),tmp,'owned',8,factory)
        self.assertEqual(result['status'],'FAIL');self.assertIsNotNone(result['worker_returncode'])
        self.assertIn('Nonzero query exit',result['primary_error']['error'])
        self.assertTrue(result['all_query_children_reaped']);self.assertEqual(calls[0],2)
        self.assertEqual(result['metrics']['coverage'],0)
    def test_reap_fault_never_retries_and_preserves_timeout(self):
        def runner(*args):
            value=run_query(*args);value['cleanup_errors'].append('injected reap audit failure');return value
        audit=Audit()
        with self.assertRaises(CaptureFailure) as c:capture(time.monotonic()+1,'owned',audit,lambda _:good(20),runner=runner)
        self.assertEqual(len(c.exception.records),1)
        self.assertIn('Query timeout',c.exception.primary)
        self.assertIn('injected reap audit failure',c.exception.records[0]['cleanup_errors'])
    def test_normal_worker_query_save_and_exit(self):
        tmp=R/'reports'/('normal-fixture-'+str(time.time_ns()))
        result=run_session(command('import time;time.sleep(.2)'),tmp,'owned',8,lambda _:good())
        self.assertEqual(result['status'],'PASS');self.assertTrue(result['all_query_children_reaped'])
        rows=[json.loads(s) for s in gzip.decompress((tmp/'query-diagnostics.jsonl.gz').read_bytes()).decode().splitlines()]
        self.assertGreaterEqual(len(rows),4);self.assertEqual(result['metrics']['coverage'],1)
    def test_cleanup_failure_preserves_primary_failure(self):
        tmp=R/'reports'/('cleanup-fixture-'+str(time.time_ns()));original=Audit.close
        def failing_close(audit):original(audit);raise RuntimeError('injected close fault')
        with patch.object(Audit,'close',failing_close):
            result=run_session(command('import time;time.sleep(20)'),tmp,'owned',8,lambda _:command('import sys;sys.exit(9)'))
        self.assertEqual(result['status'],'FAIL');self.assertIn('Nonzero query exit',result['primary_error']['error'])
        self.assertIn('injected close fault',result['secondary_errors'][0])
    def test_writer_stall_does_not_block_sampler(self):
        import threading
        release=threading.Event()
        with tempfile.TemporaryDirectory() as tmp:
            audit=Audit(pathlib.Path(tmp)/'log',write_hook=lambda:release.wait(3))
            start=time.monotonic();audit.emit({'a':1});self.assertLess(time.monotonic()-start,.1)
            time.sleep(1.1)
            with self.assertRaises(RuntimeError):audit.health()
            release.set();audit.close()
    def test_query_timestamps_and_diagnostics_complete(self):
        _,rows=self.run_capture(lambda _:good())
        q=rows[0]
        for key in ['start_mono','end_mono','elapsed_seconds','stdout','stderr','reaped','readers_joined','parser_result','identity_result','complete_information_end_mono']:self.assertIn(key,q)
        self.assertEqual(q['parser_result'],'PASS');self.assertEqual(q['identity_result'],'PASS')

if __name__=='__main__':
    began=time.monotonic();suite=unittest.defaultTestLoader.loadTestsFromTestCase(WindowTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    stamp=str(time.time_ns());report={'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'seconds':time.monotonic()-began,'real_direct_children':True,'CUDA_work':False}
    (R/'reports'/('CPU-fault-injection-'+stamp+'.json')).write_text(json.dumps({'kind':'CPU',**report},indent=2),encoding='utf-8')
    print(json.dumps(report));sys.exit(not result.wasSuccessful())
