"""Capture the exact new manifest/transport without contacting the server."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab import server_trial

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);a=p.parse_args()
    c=read_json(ROOT/a.config);assert c['check_variant']=='volume_extension'
    record={}
    class Captured(Exception):pass
    class Stream:
        def request(self,op,params,**kwargs):
            assert op=='initialize'
            size=len(json.dumps({'operation':op,'id':999999999,**params}).encode())+1024
            manifest=json.loads(base64.b64decode(params['manifest_base64']))
            record.update(full_initialize_frame_bytes=size,frame_limit=2**20,
                manifest=manifest,control_sources=len(params['files']))
            assert size<=2**20,f'Exact control frame {size} exceeds unchanged1MiB limit'
            assert manifest['new_diagnostic_identity']=='TR12'
            raise Captured()
        def close(self):pass
    parent=ROOT/'research/autonomy/engineering/frame-preflight-temp';parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent,prefix='TR12-preflight-') as tmp:
        out=Path(tmp)/'20261028T000000Z_frame-preflight_aaaaaa';out.mkdir()
        atomic_json(out/'experiment.json',{'remote_lease_epoch':read_json(ROOT/'research/autonomy/state.json')['remote_lease_epoch']+1})
        started=time.time();env={'PTCG_JOB_RUN_ID':out.name,'PTCG_JOB_DEADLINE_UNIX':str(started+c['training_wall_seconds']-10)}
        if c.get('active_clock'):
            env.update(PTCG_JOB_DEADLINE_UNIX=str(started+86400),PTCG_ACTIVE_STARTED_UNIX=str(started),
                PTCG_ACTIVE_LIMIT_SECONDS=str(c['training_wall_seconds']),PTCG_JOB_ATTEMPT='1')
        with patch.dict(os.environ,env),patch.object(server_trial,'open_readonly_stream',return_value=Stream()):
            try:server_trial.run(c,out)
            except Captured:pass
            else:raise AssertionError('Initializer not captured')
    record.update(at=utcnow(),config_sha256=sha256(ROOT/a.config),no_SSH_or_GPU_or_service_or_scientific_run=True)
    atomic_json(ROOT/'research/autonomy/engineering'/f'TR12-frame-{Path(a.config).stem}.json',record)
    print({k:v for k,v in record.items() if k!='manifest'})

if __name__=='__main__':main()
