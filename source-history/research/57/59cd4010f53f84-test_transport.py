from common import *
import os,sys,unittest
from transport import exchange,RPCError
PREFIX=r'''
import hashlib,json,os,sys,time
nonce='fixture';pid=os.getpid()
def emit(event,**kw):print(json.dumps({'event':event,**kw}),flush=True)
def hello(**extra):emit('HELLO',nonce=nonce,uid=1005,pid=pid,start_ticks='1',source_sha256='source',**extra)
def request():
 line=sys.stdin.buffer.readline();emit('REQUEST_ACK',nonce=nonce,bytes=len(line),sha256=hashlib.sha256(line).hexdigest());return line
def ready():emit('READY',nonce=nonce,pid=pid,start_ticks='1',uid=1005,CUDA_VISIBLE_DEVICES='',cores=1,server_files_written=0)
def terminal():emit('TERMINAL',nonce=nonce,pid=pid,start_ticks='1',exitcode=0,server_files_written=0)
'''
class TransportTests(unittest.TestCase):
    def run_child(self,body,callback=lambda row:row,limit=2,**kw):
        folder=R/'reports'/('transport-fixture-'+stamp());folder.mkdir()
        return exchange([sys.executable,'-I','-B','-c',PREFIX+'\n'+body],{'nonce':'fixture','large':'x'*300000},'fixture',folder,limit,callback,expected_source_sha256='source',**kw)
    def test_normal_complete_request_ack_and_terminal(self):
        r=self.run_child("hello();request();ready();emit('PROBE',status='PASS');terminal()")
        self.assertTrue(r['writer_finished'] and r['reaped']);self.assertEqual(r['request_pipe_bytes_written'],r['request_bytes']);self.assertIsNotNone(r['remote_TERMINAL'])
    def test_early_close_before_hello_never_sends_payload(self):
        with self.assertRaises(RPCError) as c:self.run_child("print('Connection closed',file=sys.stderr);sys.exit(255)")
        r=c.exception.report;self.assertEqual(r['request_pipe_bytes_written'],0);self.assertFalse(r['writer_started']);self.assertTrue(r['confirmed_transport_interruption'])
    def test_real_broken_pipe_after_hello_stage_retained(self):
        with self.assertRaises(RPCError) as c:self.run_child("os.close(0);hello();time.sleep(.2)")
        r=c.exception.report;self.assertIn('BrokenPipe',r['primary_error']);self.assertEqual(r['stage'],'REQUEST_STDIN_SEND');self.assertTrue(r['reaped']);self.assertFalse(r['confirmed_transport_interruption'])
    def test_partial_response_transport_is_distinct(self):
        with self.assertRaises(RPCError) as c:self.run_child("hello();request();ready();sys.stdout.write('{partial');sys.stdout.flush();print('Connection closed',file=sys.stderr);sys.exit(255)")
        r=c.exception.report;self.assertIsNotNone(r['request_ACK']);self.assertTrue(r['confirmed_transport_interruption']);self.assertIn('partial_response_hex',r)
    def test_partial_response_without_transport_proof_not_retryable(self):
        with self.assertRaises(RPCError) as c:self.run_child("hello();request();ready();sys.stdout.write('{partial');sys.stdout.flush();sys.exit(2)")
        self.assertFalse(c.exception.report['confirmed_transport_interruption'])
    def test_identity_mismatch_never_sends_or_retries(self):
        with self.assertRaises(RPCError) as c:self.run_child("emit('HELLO',nonce='changed',uid=1005,pid=pid,start_ticks='1',source_sha256='source');print('Connection closed',file=sys.stderr);sys.exit(255)")
        r=c.exception.report;self.assertEqual(r['request_pipe_bytes_written'],0);self.assertFalse(r['confirmed_transport_interruption'])
    def test_callback_integrity_failure_is_not_transport_retry(self):
        def reject(row):
            if row['event']=='PROBE':raise ValueError('Original SHA mismatch')
            return row
        with self.assertRaises(RPCError) as c:self.run_child("hello();request();ready();emit('PROBE');print('Connection closed',file=sys.stderr);sys.exit(255)",callback=reject)
        self.assertFalse(c.exception.report['confirmed_transport_interruption']);self.assertIn('SHA mismatch',c.exception.report['primary_error'])
    def test_hanging_child_timeout_and_reap(self):
        with self.assertRaises(RPCError) as c:self.run_child("hello();request();ready();time.sleep(30)",limit=.3)
        self.assertTrue(c.exception.report['reaped']);self.assertLess(c.exception.report['elapsed_seconds'],2)
    def test_primary_and_cleanup_failures_both_preserved(self):
        def fail():raise RuntimeError('Injected cleanup failure')
        with self.assertRaises(RPCError) as c:self.run_child("os.close(0);hello();time.sleep(.2)",cleanup_hook=fail)
        self.assertIn('BrokenPipe',c.exception.report['primary_error']);self.assertIn('Injected cleanup',c.exception.report['cleanup_errors'][0])
    def test_stderr_bounded(self):
        with self.assertRaises(RPCError) as c:self.run_child("sys.stderr.write('x'*100000);sys.stderr.flush();time.sleep(5)")
        self.assertLessEqual(len(c.exception.report['stderr']),65536);self.assertTrue(c.exception.report['reaped'])
if __name__=='__main__':
    start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TransportTests))
    save(R/'reports'/('LOCAL_TRANSPORT_TESTS-'+stamp()+'.json'),{'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'real_local_children':True,'GPU_work':False})
    charge('transport-tests',time.monotonic()-start,'Actual real local subprocess handshake/writeBrokenPipe/partial-response/identity/cleanup/timeout tests')
    sys.exit(not result.wasSuccessful())
