"""Finite Linux child-group guard; only the process group just created is killed."""
import os,signal,subprocess,time

def run_case(command,*,deadline_unix,maximum_seconds=60):
    if os.name!='posix' or not 0<maximum_seconds<=60:raise ValueError('Linux case<=60s required')
    timeout=min(maximum_seconds,deadline_unix-time.time()-5)
    if timeout<=0:raise TimeoutError('No bounded case window remains')
    child=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
    def terminate_owned_group():
        if child.poll() is None:
            if os.getpgid(child.pid)!=child.pid:raise RuntimeError('Owned process group identity changed')
            os.killpg(child.pid,signal.SIGKILL)
        child.wait(timeout=5)
    try:
        stdout,stderr=child.communicate(timeout=timeout)
        return subprocess.CompletedProcess(command,child.returncode,stdout,stderr)
    except subprocess.TimeoutExpired:
        terminate_owned_group()
        raise
    finally:
        if child.poll() is None:terminate_owned_group()
