"""One fresh resampling, inside the ORIGINAL complete-information deadline.

No retry of malformed/nonzero/identity-invalid observations. A timeout is unknown,
even when a subsequent complete inventory succeeds. Old data is never retimestamped.
"""
import hashlib,json,os,queue,subprocess,threading,time
from pathlib import Path
from sensor_reference import parse_xml,process_identity,interpret
from shared_gpu_policy import GPU

WINDOW=5.0
COMMAND_TIMEOUT=2.0
REAP_RESERVE=.25
FINISH_RESERVE=.35
OUT_LIMIT=256*1024
ERR_LIMIT=8192

class CaptureFailure(RuntimeError):
    def __init__(self,primary,records,unknown,secondary=()):
        super().__init__(primary)
        self.primary=primary;self.records=records;self.unknown=unknown;self.secondary=list(secondary)

class Audit:
    """Bounded in-memory retention plus a separate bounded diagnostic writer.

    The sampling path never opens/flushes/fsyncs a diagnostic file. Disk stalls
    fail the monitor through health()/queue capacity; they cannot extend freshness.
    """
    def __init__(self,path=None,max_bytes=64*2**20,write_hook=None):
        self.records=[];self.bytes=0;self.max_bytes=max_bytes;self.errors=[]
        self.q=queue.Queue(16);self.pending_since=None;self.stop=threading.Event()
        self.path=Path(path) if path else None;self.write_hook=write_hook
        self.thread=None
        if self.path:
            self.thread=threading.Thread(target=self._write,name='bounded-monitor-diagnostics',daemon=True);self.thread.start()
    def _write(self):
        try:
            with self.path.open('xb') as f:
                while True:
                    try:data=self.q.get(timeout=.05)
                    except queue.Empty:
                        if self.stop.is_set():break
                        continue
                    self.pending_since=time.monotonic()
                    if self.write_hook:self.write_hook()
                    f.write(data);f.flush();self.pending_since=None;self.q.task_done()
                f.flush();os.fsync(f.fileno())
        except BaseException as e:self.errors.append(type(e).__name__+': '+str(e))
    def health(self):
        if self.errors:raise RuntimeError('Diagnostic writer failed: '+self.errors[0])
        if self.pending_since is not None and time.monotonic()-self.pending_since>1:
            raise RuntimeError('Diagnostic writer exceeded1second; fail closed')
    def emit(self,value):
        self.health()
        data=(json.dumps(value,separators=(',',':'),ensure_ascii=True)+'\n').encode()
        if self.bytes+len(data)>self.max_bytes:raise RuntimeError('Diagnostic memory limit reached')
        self.records.append(value);self.bytes+=len(data)
        if self.thread:
            try:self.q.put_nowait(data)
            except queue.Full:raise RuntimeError('Diagnostic queue full; fail closed')
    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=2)
            if self.thread.is_alive():raise RuntimeError('Diagnostic writer cleanup exceeded2seconds')
        self.health()

def run_query(command,timeout,deadline):
    """Own exactly one direct child; bounded output, kill, reap and reader joins."""
    start=time.monotonic();wall=time.time()
    r={'event':'query','command':command,'start_mono':start,'start_unix':wall,
       'deadline_mono':deadline,'timeout_seconds':timeout,'returncode':None,
       'timed_out':False,'termination_requested':False,'reaped':False,
       'stdout':'','stderr':'','stdout_truncated':False,'stderr_truncated':False,
       'cleanup_errors':[],'parser_result':'NOT_RUN','identity_result':'NOT_RUN'}
    buffers={};overflow=threading.Event();threads=[];child=None
    def read(name,stream,limit):
        kept=bytearray();count=0;digest=hashlib.sha256()
        try:
            while True:
                block=stream.read1(8192)
                if not block:break
                digest.update(block);count+=len(block)
                kept.extend(block[:max(0,limit-len(kept))])
                if count>limit:overflow.set()
        except BaseException as e:r['cleanup_errors'].append(name+': '+type(e).__name__)
        finally:
            buffers[name]=(bytes(kept),count,digest.hexdigest());stream.close()
    try:
        child=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL)
        r['pid']=child.pid
        for name,stream,limit in [('stdout',child.stdout,OUT_LIMIT),('stderr',child.stderr,ERR_LIMIT)]:
            t=threading.Thread(target=read,args=(name,stream,limit),daemon=True);t.start();threads.append(t)
        until=min(start+timeout,deadline-REAP_RESERVE-FINISH_RESERVE)
        while child.poll() is None and time.monotonic()<until and not overflow.is_set():time.sleep(.005)
        if child.poll() is None:
            r['timed_out']=not overflow.is_set();r['termination_requested']=True;child.kill()
        try:child.wait(timeout=max(.001,min(REAP_RESERVE,deadline-time.monotonic()-FINISH_RESERVE)))
        except subprocess.TimeoutExpired:r['cleanup_errors'].append('Child not reaped within reserved bound')
        r['reaped']=child.poll() is not None;r['returncode']=child.returncode
        r['output_limit_exceeded']=overflow.is_set()
    except BaseException as e:r['launch_or_cleanup_error']=type(e).__name__+': '+str(e)
    finally:
        if child is not None and child.poll() is None:
            try:
                r['termination_requested']=True;child.kill();child.wait(timeout=.05)
                r['reaped']=True;r['returncode']=child.returncode
            except BaseException as e:r['cleanup_errors'].append('Emergency reap: '+type(e).__name__)
        for t in threads:t.join(timeout=.04)
        r['readers_joined']=all(not t.is_alive() for t in threads)
        for name,limit in [('stdout',OUT_LIMIT),('stderr',ERR_LIMIT)]:
            data,count,digest=buffers.get(name,(b'',0,hashlib.sha256(b'').hexdigest()))
            r[name]=data.decode('utf-8',errors='replace');r[name+'_observed_bytes']=count
            r[name+'_truncated']=count>limit;r[name+'_observed_sha256']=digest
        r['end_mono']=time.monotonic();r['end_unix']=time.time();r['elapsed_seconds']=r['end_mono']-start
    return r

def capture(deadline_mono,unit,audit,command_factory=None,identity=process_identity,expected=None,runner=run_query):
    """deadline comes from the PREVIOUS measurement's START +5s, never now+5."""
    records=[];unknown=[];expected=GPU if expected is None else expected
    def fail(message):raise CaptureFailure(message,records,unknown)
    for attempt in range(2):
        remaining=deadline_mono-time.monotonic()
        if remaining<REAP_RESERVE+FINISH_RESERVE+.10:fail('Insufficient original5second window; no further query')
        command=command_factory(attempt) if command_factory else ['nvidia-smi','-q','-x','-i',str(GPU['index'])]
        record=runner(command,min(COMMAND_TIMEOUT,remaining-REAP_RESERVE-FINISH_RESERVE),deadline_mono)
        record['attempt_index']=attempt;records.append(record)
        primary=None;raw=None;sample=None
        if record.get('timed_out'):
            primary='Query timeout; partial stdout is NOT an inventory'
            unknown.append({'start_mono':record['start_mono'],'end_mono':record['end_mono'],'cause':'query_timeout'})
        elif not record['reaped'] or not record.get('readers_joined') or record.get('cleanup_errors') or record.get('launch_or_cleanup_error'):
            primary='Query launch/reap/reader cleanup failure'
        elif record.get('output_limit_exceeded'):primary='Bounded command output exceeded'
        elif record['returncode']!=0:primary='Nonzero query exit'
        else:
            try:
                parsed=parse_xml(record['stdout'],expected);record['parser_result']='PASS'
                identities={}
                for p in parsed['processes']:
                    key=str(p['pid']);first=identity(p['pid']);second=identity(p['pid'])
                    if first!=second:raise RuntimeError('Process birth/cgroup changed during identity read')
                    identities[key]=first
                raw={'capture_started_unix':record['start_unix'],'observed_unix':record['start_unix'],
                     'returncode':0,'xml':record['stdout'],'stderr':record['stderr'],
                     'identities':identities,'identity_errors':{}}
                sample=interpret(raw,unit,expected);record['identity_result']='PASS'
                sample.update({'observed_mono':record['start_mono'],'completed_mono':time.monotonic(),
                               'completed_unix':time.time(),'fresh_resampling':attempt==1})
                if sample['completed_mono']>deadline_mono-FINISH_RESERVE/2:
                    raise RuntimeError('Parsing/identity exhausted original freshness window')
            except BaseException as e:
                primary=type(e).__name__+': '+str(e)
                if record['parser_result']!='PASS':record['parser_result']='FAIL: '+primary
                else:record['identity_result']='FAIL: '+primary
        record['complete_information_end_mono']=time.monotonic();record['primary_error']=primary
        if primary and not record.get('timed_out'):
            unknown.append({'start_mono':record['start_mono'],'end_mono':record['complete_information_end_mono'],'cause':primary})
        try:audit.emit(record)
        except BaseException as e:
            raise CaptureFailure(primary or 'Diagnostic recording failure',records,unknown,[type(e).__name__+': '+str(e)])
        if primary:
            if not record.get('timed_out') or not record['reaped'] or not record.get('readers_joined') or record['cleanup_errors'] or attempt==1:
                fail(primary)
            continue
        if unknown:
            # Include the entire uncertainty interval, through fresh parse/birth validation.
            unknown=[{'start_mono':unknown[0]['start_mono'],'end_mono':sample['completed_mono'],'cause':'timeout_then_fresh_resampling'}]
        sample['unknown_intervals']=unknown
        audit.emit({'event':'complete_inventory','sample':sample})
        return sample
    fail('At most one fresh resampling exhausted')

def metrics(samples,unknown,began,ended):
    valid=list(samples)
    if not valid or began is None or ended is None or ended<=began:
        return {'coverage':0.,'maximum_gap_seconds':None,'unknown_seconds':0.,'bracketed':False}
    gaps=[b['observed_mono']-a['observed_mono'] for a,b in zip(valid,valid[1:])]
    if any(x<0 for x in gaps):raise ValueError('Monotonic sample order invalid')
    ranges=sorted((max(began,u['start_mono']),min(ended,u['end_mono'])) for u in unknown if u['end_mono']>began and u['start_mono']<ended)
    merged=[]
    for left,right in ranges:
        if right<=left:continue
        if merged and left<=merged[-1][1]:merged[-1][1]=max(merged[-1][1],right)
        else:merged.append([left,right])
    seconds=sum(b-a for a,b in merged)
    bracketed=valid[0]['observed_mono']<=began and valid[-1]['observed_mono']>=ended
    return {'coverage':max(0.,1-seconds/(ended-began)) if bracketed else 0.,
            'unknown_seconds':seconds,'unknown_intervals_merged':merged,'bracketed':bracketed,
            'maximum_gap_seconds':max(gaps,default=0.),
            'maximum_completed_observation_age_seconds':max(s['completed_mono']-s['observed_mono'] for s in valid),
            'fresh_resampling_count':sum(s['fresh_resampling'] for s in valid)}
