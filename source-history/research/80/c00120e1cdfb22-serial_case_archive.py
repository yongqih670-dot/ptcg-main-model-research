"""Same V15 originals, serial V20 sessions; two planned sessions, no reset."""
import base64,hashlib,json,math,os,shlex,time,uuid
from pathlib import Path
import psutil
from round_scope import ROOT,PROJECT,read,sha,save,protocol_check
from accounting import available
from archive_protocol import plan,complete,validate_rows,digest
from bounded_cpu_client import verify_original,proof_size
from control_originals import verify_catalog_original
from control_lifecycle import cleanup_call
from range_sink import RangeSink
from session import Session,SessionError,retryable_preauth
SSH=['ssh','-v','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1']

def export_plan(rows,index):
    groups=[];parts=[];size=0;seen=set()
    for row in rows:
        if row['sha256'] in index or row['sha256'] in seen:continue
        seen.add(row['sha256']);offset=0
        while offset<row['bytes'] or row['bytes']==0 and offset==0:
            if size==8*2**20:groups.append(parts);parts=[];size=0
            count=min(row['bytes']-offset,8*2**20-size)
            parts.append({'row':row,'offset':offset,'bytes':count});size+=count;offset+=count
            if row['bytes']==0:break
    if parts:groups.append(parts)
    return groups

class CaseArchive:
    def __init__(self,index,folder,raw):
        from b4_archive import known_current_originals
        self.protocol=protocol_check();self.start=time.monotonic();self.case=raw['ticket']['case'];self.case_index=index
        self.folder=ROOT/'reports'/('case-'+str(index));self.batch=self.folder/'archive-cpu';self.batch.mkdir()
        self.index,cache=known_current_originals(folder,self.protocol);self.verified=set()
        self.spec={'case':self.case,'manifest_sha256':raw['ticket']['manifest_sha256']}
        self.sink=RangeSink(self.index,self.batch/'objects',self.verified)
        self.session=None;self.sessions=[];self.requests=0;self.attempts=0;self.terminal=True;self.extra_fee=0
        self.lock=PROJECT/'research/autonomy/job.lock'
        self.owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':self.case+'-originals','kind':'serial_CPU_original_archive','science_credit':0}
        save(self.lock,self.owner)
        save(self.folder/'CPU_ARCHIVE_START.json',{'source':[self.spec],'started_monotonic_ns':time.monotonic_ns(),'whole_seconds_max':2100,'authenticated_sessions_max':2,'each_CPU_job_seconds_max':1800,'request_seconds_max':600,'cache':cache})

    def guard(self,reserve=0):
        elapsed=time.monotonic()-self.start+self.extra_fee
        if elapsed+reserve>2100 or available(active_CPU_seconds=elapsed)['CPU']<reserve+120:raise TimeoutError('Original cumulative case/round CPU archive guard')
        if psutil.virtual_memory().available<8*2**30 or psutil.disk_usage(str(PROJECT)).free<20*2**30:raise MemoryError('Original local reserve')

    def open_session(self):
        if len(self.sessions)>=2:raise RuntimeError('No third archive session')
        while True:
            self.guard(40)
            folder=self.batch/('session-'+str(len(self.sessions))+'-attempt-'+str(self.attempts));folder.mkdir();self.attempts+=1
            inner=(ROOT/'serial_archive_server.py').read_text(encoding='utf-8');server=(ROOT/'session_server.py').read_text(encoding='utf-8')
            limit=min(1800,2100-(time.monotonic()-self.start)-self.extra_fee)
            params={'session_id':uuid.uuid4().hex,'inner_source_sha256':hashlib.sha256(inner.encode()).hexdigest(),'source':self.spec,'deadline_unix':time.time()+limit-2,'requests_max':32}
            code=server+'\nentry('+repr(params)+','+repr(base64.b64encode(inner.encode()).decode())+')\n'
            command=[*SSH,'/usr/bin/python3','-I','-B','-c',shlex.quote(code)]
            if len(__import__('subprocess').list2cmdline(command))>=30000:raise ValueError('Bounded Windows SSH command')
            before=time.monotonic();save(folder/'REGISTRATION.json',{'params':params,'whole_seconds_max':limit,'attempt':self.attempts,'session_source_sha256':hashlib.sha256(code.encode()).hexdigest()})
            try:
                self.terminal=False
                self.session=Session(command,params,folder,limit,20);self.sessions.append(self.session);return
            except SessionError as error:
                if not retryable_preauth(error.report):raise
                self.terminal=True
                elapsed=time.monotonic()-before;self.extra_fee+=max(0,20-elapsed)
                previous=list((ROOT/'reports').glob('case-*/archive-cpu/PREAUTH_RETRY-*.json'))
                if len(previous)>=2:raise
                delay=[30,60][len(previous)]
                save(self.batch/('PREAUTH_RETRY-'+str(len(previous))+'.json'),{'report':error.report,'delay_seconds':delay,'extra_reserved_charge_seconds':max(0,20-elapsed),'no_request_bytes_delivered':True})
                self.guard(delay+40);time.sleep(delay)

    def close_session(self):
        if self.session is None:return
        self.guard(10);self.requests+=1
        if self.requests>32:raise ValueError('Case request count including session close')
        self.session.close(self.session.folder/'close');self.session=None;self.terminal=True

    def request(self,label,body):
        self.guard(20)
        # A planned normal handover, never a retry of an interrupted request.
        need=60 if body['action']=='census' else min(600,math.ceil((body['work_bytes_upper']/(4*2**20) if body['action']=='hash_shard' else body['work_bytes_upper']*1.36/(128*2**10))*1.3+60))
        if self.session is not None and self.session.deadline-time.monotonic()<need+15:
            if len(self.sessions)>=2:raise TimeoutError('Remaining original second-session/case budget insufficient')
            self.close_session()
        if self.session is None:self.open_session()
        self.requests+=1
        if self.requests>31 or sum(len(s.report['requests']) for s in self.sessions)>31:raise ValueError('Fixed32 serial requests/case includes close')
        folder=self.batch/('request-'+str(self.requests).zfill(2)+'-'+label)
        request={**body,'source':self.spec,'sources':[self.spec],'scope_sha256':sha(ROOT/'B4_SCOPE.json'),'authority_sha256':sha(ROOT/'B4_AUTHORITY.json'),'nonce':uuid.uuid4().hex,
                 'deadline_unix':min(self.session.params['deadline_unix']-2,time.time()+595)}
        state={'census':None,'shard':None,'hashed':[],'export':None}
        def consume(row):
            event=row['event']
            if event=='READY':
                if row['uid']!=1005 or row['cores']!=1 or row['CUDA_VISIBLE_DEVICES']!='' or row['server_files_written']!=0:raise ValueError('CPU-only owned identity')
            elif event=='CENSUS':
                if state['census'] is not None or row['case']!=self.case or row['manifest_sha256']!=self.spec['manifest_sha256']:raise ValueError('Case census identity')
                validate_rows(row['rows']);state['census']=row['rows']
            elif event=='HASHED_FILE':
                value={k:v for k,v in row.items() if k!='event'};validate_rows([value],True);expected=request['rows'][len(state['hashed'])]
                if {k:value[k] for k in ('path','bytes','identity')}!=expected:raise ValueError('Full SHA source metadata differs')
                state['hashed'].append(value)
            elif event=='SHARD_COMPLETE':
                if row['rows']!=state['hashed'] or row['shard_id']!=body['shard_id'] or row['request_rows_sha256']!=body['request_rows_sha256']:raise ValueError('Hash shard binding')
                state['shard']={k:v for k,v in row.items() if k!='event'}
            elif event=='FILE':self.sink.header({k:v for k,v in row.items() if k!='event'})
            elif event=='DATA':
                metadata=self.sink.data(row);return {**{k:v for k,v in row.items() if k!='data'},**metadata}
            elif event=='RANGE_END':self.sink.range_end(row)
            elif event=='FILE_END':self.sink.finish(row)
            elif event=='EXPORT_COMPLETE':
                if row['read_bytes']!=sum(p['bytes'] for p in body['parts']):raise ValueError('Exact exported range byte count')
                state['export']=row
            elif event=='TERMINAL':
                if row['server_files_written']!=0:raise ValueError('Read-only role violated')
            else:raise ValueError('Unexpected original archive event: '+event)
            self.guard();return row
        proof=self.session.request(request,folder,consume,min(600,self.session.deadline-time.monotonic()-10))
        required={'census':'census','hash_shard':'shard','export_ranges':'export'}[body['action']]
        if state[required] is None:raise ValueError('Incomplete serial response')
        save(folder/'RESULT.json',{'status':'PASS_REQUEST_SAME_AUTHENTICATED_SESSION','state':state,'request_proof':proof})
        return state[required]

    def run(self):
        status='FAILED';primary=None
        try:
            initial=self.request('initial-census',{'action':'census','work_bytes_upper':0});shards=plan(initial)
            if not 1<=len(shards)<=8:raise ValueError('Fixed eight full-hash shards exceeded')
            save(self.folder/'FIXED_SHARD_PLAN.json',{'source_case':self.case,'shards':shards,'source_retained':True})
            results=[]
            for shard in shards:
                result=self.request('hash-'+str(shard['id']),{'action':'hash_shard','shard_id':shard['id'],'request_rows_sha256':shard['sha256'],'rows':shard['rows'],'work_bytes_upper':shard['work_bytes_upper'],'known_hashes':sorted(self.index)})
                results.append(result)
            rows=[r for result in results for r in result['rows']];groups=export_plan(rows,self.index)
            if self.requests+len(groups)+3>32:raise ValueError('Full archival cannot fit fixed request count')
            save(self.folder/'FIXED_EXPORT_RANGES.json',{'groups':groups,'new_SSH_per_range':False,'partial_not_promoted_until_full_SHA':True})
            for i,parts in enumerate(groups):self.request('export-'+str(i),{'action':'export_ranges','parts':parts,'work_bytes_upper':sum(p['bytes'] for p in parts)})
            if self.sink.current is not None:raise ValueError('Incomplete range original')
            for row in rows:
                h=row['sha256']
                if h not in self.index or proof_size(self.index[h])!=row['bytes']:raise ValueError('Missing exact original')
                if h not in self.verified:verify_catalog_original(self.index[h],row);self.verified.add(h)
            final=self.request('final-census',{'action':'census','work_bytes_upper':0})
            self.close_session()
            for result in results:result['all_exact_local_bytes_verified']=True
            proof=complete(initial,final,shards,results);proof.update(source_case=self.case,original_source_manifest_sha256=self.spec['manifest_sha256'],CPU_jobs=len(self.sessions),all_normal_CPU_exits=True)
            used={r['sha256'] for r in proof['files']};save(self.folder/'VERIFIED_ORIGINALS.json',{h:self.index[h] for h in sorted(used)})
            save(self.folder/'COMPLETE_ORIGINAL_CATALOG.json',proof);status='PASS';return proof
        except BaseException as error:
            primary=error;save(self.folder/'ARCHIVE_FIRST_EXCEPTION.json',{'type':type(error).__name__,'error':str(error),'source_case':self.case});raise
        finally:
            cleanup=[]
            if self.session is not None and not self.session.finished:
                try:self.session.fail(primary or RuntimeError('Incomplete session lifecycle'))
                except SessionError as e:cleanup.append(e.report)
            cleanup_call(cleanup,'sink_close',self.sink.close_partial)
            elapsed=time.monotonic()-self.start+self.extra_fee
            save(self.folder/'CPU_ARCHIVE_COST.json',{'aggregation_id':self.case+'-originals','kind':'CPU','charged_seconds':elapsed,'status':status,'terminal_proven':self.terminal,'all_CPU_sessions_requests_backoffs_included_once':True,'sessions':len(self.sessions),'requests':self.requests,'cleanup':cleanup,'science_credit':0})
            def release_lock():
                if self.terminal and read(self.lock)==self.owner:self.lock.unlink()
            cleanup_call(cleanup,'lock_release',release_lock)
            if cleanup and primary is None:raise RuntimeError('Archive cleanup failed: '+str(cleanup))
            if elapsed>2100 and primary is None:raise TimeoutError('Original2100s case archive exceeded')
