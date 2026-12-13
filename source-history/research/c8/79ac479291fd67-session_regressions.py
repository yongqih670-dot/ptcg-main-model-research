from round_scope import ROOT as R,save
import hashlib,time,uuid
def stamp():return str(time.time_ns())
from session import Session,SessionError,retryable_preauth
import os,sys,unittest
INNER=r'''
import json,os,sys,time
Q=json.loads(sys.stdin.readline())
def emit(event,**kw):print(json.dumps({'event':event,**kw}),flush=True)
emit('READY',nonce=Q['nonce'],pid=os.getpid(),start_ticks='fixture',uid=1005,cores=1,CUDA_VISIBLE_DEVICES='',server_files_written=0)
if Q['action']=='hang':time.sleep(30)
if Q['action']=='error':raise ValueError('Deliberate request failure')
if Q['action']=='partial':sys.stdout.write('{partial');sys.stdout.flush();sys.exit(3)
if Q['action']=='badnonce':emit('TERMINAL',nonce='wrong',pid=os.getpid(),start_ticks='fixture',exitcode=0,server_files_written=0)
else:emit('PROBE',nonce=Q['nonce'],pid=os.getpid(),length=len(Q.get('body','')))
emit('TERMINAL',nonce=Q['nonce'],pid=os.getpid(),start_ticks='fixture',exitcode=0,server_files_written=0)
'''
class Tests(unittest.TestCase):
    def params(self):return {'session_id':'fixture','inner_source_sha256':hashlib.sha256(INNER.encode()).hexdigest(),'source':{'case':'fixture'},'deadline_unix':time.time()+20,'requests_max':8}
    def start(self,custom=None,hello_limit=2):
        folder=R/'reports'/('session-fixture-'+stamp());folder.mkdir();p=self.params()
        code=custom if custom else "import sys,os;sys.path.insert(0,"+repr(str(R))+");from session_server import serve;serve("+repr(INNER)+","+repr(p)+",{'uid':1005,'pid':os.getpid(),'start_ticks':'fixture'})"
        return Session([sys.executable,'-I','-B','-c',code],p,folder,whole_limit=5,hello_limit=hello_limit),folder
    def req(self,s,folder,action='probe',callback=lambda row:row,limit=2):
        return s.request({'action':action,'source':s.params['source'],'nonce':uuid.uuid4().hex,'deadline_unix':s.params['deadline_unix'],'body':'x'*300000},folder/('request-'+str(s.seq)),callback,limit)
    def test_two_large_requests_same_process_and_one_hello(self):
        s,f=self.start();a=self.req(s,f);b=self.req(s,f);r=s.close(f/'close')
        self.assertEqual(a['READY']['pid'],b['READY']['pid']);self.assertEqual(r['SSH_processes_started'],1)
        self.assertEqual(r['returncode'],0);self.assertTrue(r['reaped']);self.assertEqual(r['session_terminal']['requests'],2)
    def test_preauth_refusal_zero_payload_retryable(self):
        with self.assertRaises(SessionError) as c:self.start("import sys;print('Exceeded MaxStartups',file=sys.stderr);sys.exit(255)")
        self.assertTrue(retryable_preauth(c.exception.report));self.assertEqual(c.exception.report['request_pipe_bytes'],0)
    def test_authenticated_failure_not_retried(self):
        s,f=self.start()
        with self.assertRaises(SessionError) as c:self.req(s,f,'error')
        self.assertFalse(retryable_preauth(c.exception.report));self.assertTrue(c.exception.report['reaped'])
    def test_incomplete_response_is_failure(self):
        s,f=self.start()
        with self.assertRaises(SessionError) as c:self.req(s,f,'partial')
        self.assertIn('response line',c.exception.report['primary_error']);self.assertIn('invalid_response_prefix_hex',c.exception.report);self.assertFalse(retryable_preauth(c.exception.report))
    def test_wrong_nonce_stops(self):
        s,f=self.start()
        with self.assertRaises(SessionError) as c:self.req(s,f,'badnonce')
        self.assertTrue(c.exception.report['reaped']);self.assertFalse(retryable_preauth(c.exception.report))
    def test_hanging_authenticated_request_bounded(self):
        s,f=self.start()
        with self.assertRaises(SessionError) as c:self.req(s,f,'hang',limit=.3)
        self.assertTrue(c.exception.report['reaped']);self.assertLess(c.exception.report['elapsed_seconds'],2)
    def test_identity_mismatch_never_sends(self):
        bad="import json,os;print(json.dumps({'event':'SESSION_HELLO','session_id':'wrong','uid':1005,'pid':os.getpid(),'inner_source_sha256':'bad'}),flush=True)"
        with self.assertRaises(SessionError) as c:self.start(bad)
        self.assertEqual(c.exception.report['request_pipe_bytes'],0);self.assertFalse(retryable_preauth(c.exception.report))
    def test_no_parallel_or_recursive_request(self):
        s,f=self.start()
        def callback(row):
            if row['event']=='PROBE':self.req(s,f)
            return row
        with self.assertRaises(SessionError) as c:self.req(s,f,callback=callback)
        self.assertIn('serial request',c.exception.report['primary_error'])
    def test_callback_hash_failure_preserved(self):
        s,f=self.start()
        def callback(row):
            if row['event']=='PROBE':raise ValueError('Original SHA mismatch')
            return row
        with self.assertRaises(SessionError) as c:self.req(s,f,callback=callback)
        self.assertIn('Original SHA mismatch',c.exception.report['primary_error'])
    def test_retry_classifier_excludes_auth_and_data(self):
        base={'returncode':255,'hello':None,'request_pipe_bytes':0,'stderr':'Exceeded MaxStartups'}
        self.assertTrue(retryable_preauth(base))
        self.assertFalse(retryable_preauth({**base,'stderr':'Authenticated to host; Exceeded MaxStartups'}))
        self.assertFalse(retryable_preauth({**base,'request_pipe_bytes':1}))
        self.assertFalse(retryable_preauth({**base,'hello':{'pid':1}}))
if __name__=='__main__':
    start=time.monotonic();r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    save(R/'reports'/('SESSION_TESTS-'+stamp()+'.json'),{'status':'PASS' if r.wasSuccessful() else 'FAIL','tests':r.testsRun,'failures':len(r.failures),'errors':len(r.errors),'actual_local_subprocesses':True,'GPU_work':False})
    charge('local-session-tests',time.monotonic()-start,'Actual persistent-process sequential ACK/large-body/close/refusal/identity/error/timeout tests')
    sys.exit(not r.wasSuccessful())
