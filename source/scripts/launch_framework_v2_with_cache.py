"""Run the original registered runner and prepare its local receive cache once.

This helper never creates a server lease, schedules another job, changes state,
or contacts the server. All execution remains in scripts/run_experiment.py.
"""
from pathlib import Path
import argparse,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from ptcg_lab.io import read_json,sha256
from framework_v2_archive_cache import apply
p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--label',required=True);p.add_argument('--wall-seconds',type=int,default=4800);a=p.parse_args()
config=a.config.resolve();assert config.is_relative_to(ROOT)
state=read_json(ROOT/'research/autonomy/state.json');assert state['active_job'] is None
known=set(state['engineering_scopes']['framework_efficiency_v2']['run_ids']);expected=sha256(config)
command=[sys.executable,'-B',str(ROOT/'scripts/run_experiment.py'),'--config',str(config),'--label',a.label,'--wall-seconds',str(a.wall_seconds)]
process=subprocess.Popen(command,cwd=ROOT);cached=False;error=None
while process.poll() is None:
    if not cached:
        try:
            current=read_json(ROOT/'research/autonomy/state.json')
            created=set(current['engineering_scopes']['framework_efficiency_v2']['run_ids'])-known
            if created:
                assert len(created)==1;run_id=created.pop()
                assert sha256(ROOT/'runs'/run_id/'config.json')==expected
                try:apply(run_id)
                except Exception as e:
                    error=repr(e);print(json.dumps({'local_cache_preparation_error':error,'run_id':run_id}),flush=True)
                cached=True
        except OSError:pass  # an atomic state publication may briefly hold its file
    time.sleep(.1)
code=process.wait()
if code:raise SystemExit(code)
if not cached or error:raise SystemExit('Original job ended; cache setup requires review before comparing speed')
