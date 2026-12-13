"""Exercise exact manifest construction without SSH, service, GPU or ledger run."""
import argparse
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

parser=argparse.ArgumentParser();parser.add_argument('--config',default='configs/tr11-basic-learning-3CPU-authorized-window.json');args=parser.parse_args()
config_path=ROOT/args.config;config=read_json(config_path)
class Captured(Exception):pass
record={}
class Stream:
    def request(self,op,params,**kwargs):
        assert op=='initialize'
        frame=json.dumps({'operation':op,'id':999999999,**params}).encode()
        record.update(full_initialize_frame_bytes=len(frame)+1024,frame_limit=1024**2,
            manifest=json.loads(__import__('base64').b64decode(params['manifest_base64'])),
            control_sources=len(params['files']))
        assert len(frame)+1024<=1024**2,'Control frame would exceed hard1MiB transport limit'
        raise Captured()
    def close(self):pass

parent=(ROOT/'research/autonomy/engineering/frame-preflight-temp').resolve()
assert ROOT in parent.parents;parent.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=parent,prefix='TR11-preflight-') as tmp:
    output=(Path(tmp)/'20261027T000000Z_frame-preflight_aaaaaa').resolve();assert parent in output.parents
    output.mkdir()
    atomic_json(output/'experiment.json',{'remote_lease_epoch':read_json(ROOT/'research/autonomy/state.json')['remote_lease_epoch']+1})
    deadline=min(time.time()+28790,config.get('TR11_original_remote_deadline_unix',float('inf'))-1)
    with patch.dict(os.environ,{'PTCG_JOB_RUN_ID':output.name,'PTCG_JOB_DEADLINE_UNIX':str(deadline)}),patch.object(server_trial,'open_readonly_stream',return_value=Stream()):
        try:server_trial.run(config,output)
        except Captured:pass
        else:raise AssertionError('No SSH initializer was captured')
record.update(at=utcnow(),config_sha256=sha256(config_path),
    no_SSH_or_GPU_or_service_or_scientific_run=True)
atomic_json(ROOT/'research/autonomy/engineering/TR11-authorized-runtime-source-frame-preflight-20261027.json',record)
print({k:v for k,v in record.items() if k!='manifest'})
