"""Keep only this bounded PAM session alive; no scheduling or heartbeat."""
from pathlib import Path
import hashlib,json,math,os,signal,sys,time


def main():
    config=json.loads(Path(sys.argv[1]).read_text());path=Path(config['lease']['path']);assert path.resolve()==path and path.stat().st_uid==os.getuid()==1005
    assert hashlib.sha256(path.read_bytes()).hexdigest()==config['lease']['sha256'];lease=json.loads(path.read_text())
    assert lease['deadline_unix']-lease['activated_unix']<=21600 and time.time()<lease['deadline_unix']
    signal.signal(signal.SIGHUP,signal.SIG_IGN);signal.signal(signal.SIGALRM,signal.SIG_DFL);signal.alarm(max(1,math.ceil(lease['deadline_unix']-time.time())))
    group=next(v[3:] for v in Path('/proc/self/cgroup').read_text().splitlines() if v.startswith('0::'))
    assert 'session-' in group and group.endswith('.scope') and '/user@' not in group
    value={'pid':os.getpid(),'start_ticks':Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19],
        'cgroup':group,'session_scope':group.split('/')[-1],'deadline_unix':lease['deadline_unix'],'no_scientific_work_or_network':True}
    with Path(config['receipt']).open('x') as f:json.dump(value,f);f.flush();os.fsync(f.fileno())
    while time.time()<lease['deadline_unix']:
        if Path(config['released']).exists():
            released=json.loads(Path(config['released']).read_text())
            if released.get('native_active_run_id') is None:break
        time.sleep(min(5,max(0,lease['deadline_unix']-time.time())))


if __name__=='__main__':main()
