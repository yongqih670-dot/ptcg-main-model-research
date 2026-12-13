"""One <=300s local control-chain difference attempt; failure stops the round."""
import ast,base64,copy,gzip,hashlib,io,json,os,pathlib,subprocess,sys,tempfile,time,unittest,uuid
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from round_scope import read,save,sha,validate_scope,validate_authority,validate_role
from range_sink import RangeSink
from window_sensor import Audit
from live_observation import publish,read_live
from session import Session,SessionError
from archive_protocol import digest
from serial_case_archive import export_plan
from module_provenance import bind_current
PROVENANCE=bind_current()
from streaming_trace import replay_stream

XML='<nvidia_smi_log><driver_version>615.71.09</driver_version><gpu><uuid>GPU-00000000-0000-0000-0000-12b9377cbe7e</uuid><product_name>NVIDIA GeForce RTX 4090 D</product_name><fb_memory_usage><total>49140 MiB</total><free>49000 MiB</free></fb_memory_usage><processes></processes></gpu></nvidia_smi_log>'
INNER=r'''
import json,os,sys,hashlib,gzip,base64
Q=json.loads(sys.stdin.readline())
def emit(event,**kw):print(json.dumps({'event':event,**kw}),flush=True)
identity={'pid':os.getpid(),'start_ticks':'fixture'}
emit('READY',nonce=Q['nonce'],uid=1005,cores=1,CUDA_VISIBLE_DEVICES='',server_files_written=0,**identity)
r=Q['row'];offset=Q['offset'];left=Q['bytes']
if offset==0:emit('FILE',**r)
while left:
 raw=b'x'*min(left,2**20);encoded=gzip.compress(raw,mtime=0)
 emit('DATA',sha256=r['sha256'],offset=offset,codec='gzip',raw_chunk_bytes=len(raw),raw_chunk_sha256=hashlib.sha256(raw).hexdigest(),gzip_chunk_sha256=hashlib.sha256(encoded).hexdigest(),data=base64.b64encode(encoded).decode());offset+=len(raw);left-=len(raw)
emit('RANGE_END',sha256=r['sha256'],offset=offset,identity=r['identity'])
if offset==r['bytes']:emit('FILE_END',sha256=r['sha256'],bytes=r['bytes'])
emit('TERMINAL',nonce=Q['nonce'],exitcode=0,server_files_written=0,**identity)
'''

class Integration(unittest.TestCase):
    def test_current_module_provenance_in_fresh_processes(self):
        old=ROOT.parent/'v18_20261109_log_archive_acceptance';records=[]
        for mode in ['clean','polluted_path','cached_old']:
            code='import sys,json;sys.path.insert(0,'+repr(str(ROOT))+');import module_provenance;'
            if mode=='polluted_path':code+='sys.path.insert(0,'+repr(str(old))+');'
            if mode=='cached_old':code+='sys.path.insert(0,'+repr(str(old))+');import monitor_session;'
            code+='print(json.dumps(module_provenance.bind_current()))'
            result=subprocess.run([sys.executable,'-I','-B','-c',code],capture_output=True,text=True,timeout=5)
            if mode=='cached_old':self.assertNotEqual(result.returncode,0);self.assertIn('Cached module source mismatch',result.stderr)
            else:self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(json.loads(result.stdout),PROVENANCE)
            records.append({'mode':mode,'native_exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
        save(ROOT/'reports'/('MODULE_PROVENANCE-'+uuid.uuid4().hex+'.json'),{'status':'PASS','records':records,'actual_fresh_children':True})

    def test_exact_authority_caps_and_remote_validators(self):
        s=read(ROOT/'B4_SCOPE.json');a=read(ROOT/'B4_AUTHORITY.json');validate_authority(a,sha(ROOT/'B4_SCOPE.json'),s)
        for key,value in [('CPU_total_seconds_max',9481),('CPU_case_archive_seconds_max',2101),('CPU_request_seconds_max',601),('extra_archive_preauth_attempts_max',3),('project_CPU_cap',80)]:
            with self.assertRaises(ValueError):validate_scope({**s,key:value})
        local=ast.parse((ROOT/'round_scope.py').read_text(encoding='utf-8'));remote=ast.parse((ROOT/'remote_job.py').read_text(encoding='utf-8'))
        for name in ['validate_scope','validate_authority','validate_role']:
            left=next(n for n in local.body if isinstance(n,ast.FunctionDef) and n.name==name);right=next(n for n in remote.body if isinstance(n,ast.FunctionDef) and n.name==name)
            self.assertEqual(ast.dump(left),ast.dump(right))
        with self.assertRaises(ValueError):validate_role('GPU','checkpoint_watchdog.py',['B','baseline'],9960,4,True,4)

    def test_original_math_input_environment_and_archive_core_reused(self):
        old=ROOT.parent/'v16_20261108_B4_forward'
        for name in ['full_worker.py','real_inputs.py','full_parity.py','cold_points.py','native_replay.py','INPUT_SOURCES.json','NATIVE_INPUTS.json']:
            self.assertEqual((ROOT/name).read_bytes(),(old/name).read_bytes(),name)
        def functions(path):return {n.name:ast.dump(n) for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
        for name in ['input_source','environment','bind','live']:
            self.assertEqual(functions(ROOT/'runtime.py')[name],functions(old/'runtime.py')[name],name)
        v15=ROOT.parent/'v15_20261108_remaining_cpu_archive'
        for name in ['guard','ident','original_path','census','chunks']:
            self.assertEqual(functions(ROOT/'serial_archive_server.py')[name],functions(v15/'server_readonly.py')[name],name)
        self.assertIn("'scope_sha256'",(ROOT/'serial_archive_server.py').read_text())
        for variant in ['baseline','candidate']:
            for p in (old/variant).rglob('*.py'):self.assertEqual(p.read_bytes(),(ROOT/variant/p.relative_to(old/variant)).read_bytes())

    def test_live_publication_identity_staleness_missing_and_malformed(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'reports') as tmp:
            p=pathlib.Path(tmp)/'latest.json';now=time.monotonic();wall=time.time()
            s={'observed_mono':now,'completed_mono':now,'observed_unix':wall,'supported':True,'foreign_process_count':0,'SM':0,'memory':0,'framebuffer_MiB':0,'owned_GPU_MiB':1,'owned_identities':{}}
            with self.assertRaises(FileNotFoundError):read_live(p,'own','inv')
            publish(p,s,'own','inv');self.assertEqual(read_live(p,'own','inv',now,wall),s)
            with self.assertRaises(ValueError):read_live(p,'other','inv',now,wall)
            with self.assertRaises(ValueError):read_live(p,'own','newinv',now,wall)
            with self.assertRaises(RuntimeError):read_live(p,'own','inv',now+5.01,wall+5.01)
            p.write_text('{bad',encoding='utf-8')
            with self.assertRaises(ValueError):read_live(p,'own','inv',now,wall)

    def test_compute_save_cold_stdin_ACK_normal_exit_and_stream_replay(self):
        from monitor_session import run_session
        folder=ROOT/'reports'/('full-chain-fixture-'+uuid.uuid4().hex);folder.mkdir()
        script="from pathlib import Path;import json,sys; p=Path("+repr(str(folder))+ "); assert (p/'shared-load-latest.json').exists(); value=sys.stdin.readline().strip(); assert value=='ACK'; (p/'saved.bin').write_bytes(b'full-state'); assert (p/'saved.bin').read_bytes()==b'full-state'; (p/'cold-proof.json').write_text(json.dumps({'exact':True}));"
        pipe=(folder/'stdin.txt');pipe.write_text('ACK\n',encoding='utf-8')
        with pipe.open('rb') as source:
            result=run_session([sys.executable,'-I','-B','-c',script],folder,'own.service',8,command_factory=lambda _:[sys.executable,'-I','-B','-c','print('+repr(XML)+')'],publish=lambda s:publish(folder/'shared-load-latest.json',s,'own.service','inv'),worker_stdin=source,audit_options={'decoded_limit':2*2**30,'physical_limit':128*2**20})
        self.assertEqual(result['status'],'PASS');self.assertEqual((folder/'saved.bin').read_bytes(),b'full-state')
        with gzip.open(folder/'query-diagnostics.jsonl.gz','rb') as stream:proof=replay_stream(result,stream,'own.service')
        self.assertEqual(proof['coverage'],1);self.assertGreaterEqual(proof['queries'],2)
        bad=copy.deepcopy(result);bad['samples'][0]['observed_unix']+=.1
        with gzip.open(folder/'query-diagnostics.jsonl.gz','rb') as stream:
            with self.assertRaises(AssertionError):replay_stream(bad,stream,'own.service')

    def test_two_normal_authenticated_sessions_range_resume_exact_original(self):
        folder=ROOT/'reports'/('range-chain-'+uuid.uuid4().hex);folder.mkdir();size=17*2**20;h=hashlib.sha256(b'x'*size).hexdigest()
        row={'path':'long-log.gz','bytes':size,'identity':[1,2,size,4,5,1005,33152],'sha256':h,'full_server_hash_verified':True,'missing_original_exported':True}
        index={};sink=RangeSink(index,folder/'objects',set());peers=[]
        for number,parts in enumerate([[(0,8*2**20)],[(8*2**20,8*2**20),(16*2**20,2**20)]]):
            params={'session_id':uuid.uuid4().hex,'inner_source_sha256':hashlib.sha256(INNER.encode()).hexdigest(),'source':{'case':'fixture'},'deadline_unix':time.time()+60,'requests_max':8}
            code='import os,sys;sys.path.insert(0,'+repr(str(ROOT))+');from session_server import serve;serve('+repr(INNER)+','+repr(params)+",{'uid':1005,'pid':os.getpid(),'start_ticks':'fixture'})"
            s=Session([sys.executable,'-I','-B','-c',code],params,folder/('session-'+str(number)),60,3);peers.append(s.report['hello']['pid'])
            def consume(r):
                if r['event']=='FILE':sink.header({k:v for k,v in r.items() if k!='event'})
                elif r['event']=='DATA':return {k:v for k,v in {**r,**sink.data(r)}.items() if k!='data'}
                elif r['event']=='RANGE_END':sink.range_end(r)
                elif r['event']=='FILE_END':sink.finish(r)
                return r
            for offset,count in parts:s.request({'action':'ranges','source':params['source'],'nonce':uuid.uuid4().hex,'deadline_unix':params['deadline_unix'],'row':row,'offset':offset,'bytes':count},folder/('range-'+str(offset)),consume,10)
            s.close(folder/('close-'+str(number)));self.assertEqual(s.report['returncode'],0)
            if number==0:self.assertIsNotNone(sink.current);self.assertNotIn(h,index);self.assertTrue((folder/'objects'/(h+'.partial')).exists())
        self.assertIsNone(sink.current);self.assertEqual(hashlib.sha256(pathlib.Path(index[h]['source']).read_bytes()).hexdigest(),h)

    def test_range_gap_corruption_and_partial_never_promoted(self):
        folder=ROOT/'reports'/('range-faults-'+uuid.uuid4().hex);folder.mkdir();raw=b'abcdef';h=hashlib.sha256(raw).hexdigest();row={'path':'a','bytes':6,'identity':[1,2,6,4,5,1005,33152],'sha256':h,'full_server_hash_verified':True,'missing_original_exported':True};index={};sink=RangeSink(index,folder/'objects',set());sink.header(row)
        encoded=gzip.compress(raw,mtime=0);data={'sha256':h,'offset':1,'codec':'gzip','raw_chunk_bytes':6,'raw_chunk_sha256':h,'gzip_chunk_sha256':hashlib.sha256(encoded).hexdigest(),'data':base64.b64encode(encoded).decode()}
        with self.assertRaises(ValueError):sink.data(data)
        with self.assertRaises(ValueError):sink.data({**data,'offset':0,'gzip_chunk_sha256':'0'*64})
        with self.assertRaises(ValueError):sink.finish({'sha256':h,'bytes':6})
        self.assertNotIn(h,index);sink.close_partial()

    def test_long_log_12000_records_lossless_quota_and_bounded_RAM(self):
        original=ROOT.parent/'v18_20261109_log_archive_acceptance/STORAGE_FIXTURE.jsonl'
        with original.open(encoding='utf-8') as source:record=next(json.loads(line) for line in source if json.loads(line)['event']=='query')
        line=(json.dumps(record,separators=(',',':'),ensure_ascii=True)+'\n').encode();target=ROOT/'reports'/('long-log-'+uuid.uuid4().hex+'.gz');a=Audit(target,decoded_limit=2*2**30,physical_limit=128*2**20);expected=hashlib.sha256()
        for i in range(12000):
            a.emit(record);expected.update(line)
            if i%8==7:a.q.join()
        a.close();h=hashlib.sha256()
        with gzip.open(target,'rb') as source:
            while block:=source.read(2**20):h.update(block)
        self.assertEqual(h.hexdigest(),expected.hexdigest());self.assertLessEqual(a.retained_bytes,2*2**20);self.assertLessEqual(a.queue_high_watermark,16);self.assertLessEqual(a.physical_bytes,128*2**20)
        small=Audit(max_bytes=1)
        with self.assertRaises(RuntimeError):small.emit(record)

    def test_failure_classification_and_timer_contains_archive(self):
        from failure_policy import classify
        e={k:True for k in ['native0','full_numeric_restore_checkpoint_monitor_pass','complete_originals_and_ACKs','frozen_timer_complete','measurement_sources_unchanged','exception_outside_frozen_timer','report_only']}
        self.assertEqual(classify(e),'A_HOLD_REPORT_RECONSTRUCTION_ONLY')
        self.assertEqual(classify({**e,'monitor_pass':False}),'C_INVALID_STOP_GPU')
        self.assertNotEqual(classify({**e,'complete_originals_and_ACKs':False}),'A_HOLD_REPORT_RECONSTRUCTION_ONLY')
        from case_evidence import complete_required
        raw={'summary':{}};tmp=ROOT/'reports'/('timer-'+uuid.uuid4().hex);tmp.mkdir()
        (tmp/'reports').mkdir();case=tmp/'reports/case-0';case.mkdir()
        save(case/'COMPLETE_ORIGINAL_CATALOG.json',{'census_exact':True,'all_original_server_bytes_freshly_hashed':True,'all_exact_local_original_bytes_verified':True})
        save(case/'CPU_ARCHIVE_COST.json',{'status':'PASS','terminal_proven':True,'charged_seconds':7});save(case/'VERIFIED_ORIGINALS.json',{})
        save(tmp/'PERFORMANCE_PROTOCOL.json',{});save(tmp/'stdout.json',{});save(tmp/'receipt.json',{'charged_seconds':10})
        start=1000000000;protocol={'order':[{'variant':'baseline'}]}
        with patch('case_evidence.ROOT',tmp),patch('case_evidence.validate_gpu',return_value=(raw,{})),patch('case_evidence.time.monotonic_ns',return_value=start+17000000000):
            marker=complete_required(0,'fixture',tmp,protocol,start)
        self.assertEqual(marker['primary_end_to_end_seconds'],17);self.assertEqual(marker['required_CPU_archive_seconds'],7)

def main():
    start=time.monotonic();suite=unittest.defaultTestLoader.loadTestsFromTestCase(Integration)
    import importlib.util
    for path,label in [(ROOT.parent/'v18_20261109_log_archive_acceptance/test_window.py','window_regressions'),(ROOT/'session_regressions.py','session_regressions')]:
        spec=importlib.util.spec_from_file_location(label,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        if hasattr(module,'R'):module.R=ROOT
        bind_current()
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    success=result.wasSuccessful() and time.monotonic()-start<=300
    save(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json',{'status':'PASS' if success else 'FAIL','checks':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'actual_seconds':time.monotonic()-start,'maximum_seconds':300,'one_attempt':True,'real_local_children':True,'GPU_work':False,'science_credit':0,
         'source_hashes':{p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob('*.py') if 'reports' not in p.relative_to(ROOT).parts and '__pycache__' not in p.relative_to(ROOT).parts}})
    if not success:save(ROOT/'reports/STOP_LOSS.json',{'status':'CPU_INTEGRATION_FAILED_STOP_NO_GPU','no_retry_or_replacement_round':True})
    sys.exit(not success)
if __name__=='__main__':main()
