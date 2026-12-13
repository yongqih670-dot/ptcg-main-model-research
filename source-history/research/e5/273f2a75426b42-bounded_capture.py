import hashlib,subprocess,threading,time
REAP_RESERVE=.25
FINISH_RESERVE=.35
OUT_LIMIT=256*1024
ERR_LIMIT=8192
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
