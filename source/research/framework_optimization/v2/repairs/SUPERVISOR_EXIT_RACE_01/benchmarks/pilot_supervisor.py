"""Finite test-child supervision, not a research dispatcher or scheduler."""
import json,os,subprocess,time
from pathlib import Path
import psutil
from ptcg_lab.processes import KillOnCloseJob

def run(command,*,cwd,console,receipt,progress,stop_file):
    started=time.monotonic();job=KillOnCloseJob();samples=[];peak=0;last_signature=None;last_progress=time.monotonic();stalled=False
    try:
        with Path(console).open('wb') as output:
            child=subprocess.Popen(command,cwd=cwd,stdout=output,stderr=subprocess.STDOUT,start_new_session=os.name!='nt',creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0)
            process=psutil.Process(child.pid);created=process.create_time()
            if job.handle:
                if not job.kernel.AssignProcessToJobObject(job.handle,int(child._handle)):
                    import ctypes
                    raise ctypes.WinError(ctypes.get_last_error())
            else:job.assign(child.pid)
            bound={child.pid:created}
            while child.poll() is None:
                if process.create_time()!=created:raise RuntimeError('Owned pilot PID identity changed')
                family=[process,*process.children(recursive=True)];io_total=[0,0];rss=0
                for p in family:
                    try:
                        if p.pid not in bound:
                            captured=p.create_time()
                            if not p.is_running():continue
                            job.assign(p.pid);bound[p.pid]=captured
                        if p.create_time()!=bound[p.pid]:raise RuntimeError('Owned descendant PID reused')
                        rss+=p.memory_info().rss;io=p.io_counters();io_total[0]+=io.read_bytes;io_total[1]+=io.write_bytes
                    except psutil.NoSuchProcess:pass
                peak=max(peak,rss)
                stamp=Path(progress).stat().st_mtime_ns if Path(progress).exists() else 0
                signature=(*io_total,stamp)
                if signature!=last_signature:last_signature=signature;last_progress=time.monotonic()
                if time.monotonic()-last_progress>600:
                    Path(stop_file).write_text(json.dumps({'reason':'own engineering worker made no I/O or phase/minibatch progress for600s','source':'finite pilot supervisor'}),encoding='utf-8');stalled=True;break
                if len(samples)<4096:samples.append(dict(elapsed=time.monotonic()-started,RSS=rss,read=io_total[0],write=io_total[1]))
                time.sleep(1)
            if stalled:
                try:child.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    if process.create_time()!=created:raise RuntimeError('Refuse stop of changed identity')
                    if os.name=='nt':job.close()
                    else:
                        import signal
                        if os.getpgid(child.pid)!=child.pid:raise RuntimeError('Owned child group changed')
                        os.killpg(child.pid,signal.SIGTERM)
                    child.wait(timeout=30)
            code=child.wait()
        report=dict(returncode=code,seconds=time.monotonic()-started,PID=child.pid,created=created,owned_tree_peak_RSS_observed_bytes=peak,
                    samples=samples,no_progress_stop=stalled,administrative_total_time_cap=None)
        Path(receipt).write_text(json.dumps(report,indent=2),encoding='utf-8');return report
    finally:job.close()
