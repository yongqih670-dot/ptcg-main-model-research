"""Use an excluded official BO3 in each seat to verify the local source route."""
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

from ptcg_lab import evaluate
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_control import FOLLOW
from scripts.hs4_register import ref,verify


def main():
    start=time.monotonic(); cfg=read_json(FOLLOW/'LINUX_ROUTE_PROTOCOL.json')
    schedule=read_json(verify(cfg['fresh_schedule'])); opponent=schedule['opponents'][0]
    out=FOLLOW/'LOCAL_ENGINEERING_BO3'; out.mkdir()
    config={'candidate':schedule['A'],'reference':opponent['policy'],'cell_id':opponent['opponent_id'],'workers':2,
        'series_count':2,'policy_seed':20261124960,'save_all_replays':True,'reference_process_isolation':True,'PF1_stream_replay':True}
    episodes=[]; rows=[]
    for result in evaluate.run_rows(config,[0,1],out):
        sid=result['series_id']
        if (result['result']=='error' or result['statuses']!=['DONE','DONE'] or result['policy_invalid_count']
                or result['internal_random_fallback_count'] or result['candidate_seat']!=sid):
            raise ValueError('Local official match could not reproduce the normal full BO3 environment')
        episodes.append(ref(out/f'episode-{sid:05d}.json.gz'))
        rows.append({'seat':sid,'series_seconds':result['seconds'],'names':result['names']})
    if len({row['seat'] for row in rows})!=2:
        raise ValueError('Both independently tested seats are required')
    atomic_json(FOLLOW/'LOCAL_ENGINEERING_RECEIPT.json',{'at':utcnow(),'fixture_only':True,'scope':'Administrative fixture with disjoint policy seed. Zero validation or formal credit. Exclude both complete fingerprints.',
        'source_BO3':2,'policy_seed':config['policy_seed'],'replays':episodes,'rows':rows,
        'runtime':ref(ROOT/'ptcg_lab/evaluate.py'),'CPU_seconds':time.monotonic()-start})
    print('Both official Windows BO3 seats completed normally.',flush=True)


if __name__=='__main__':
    main()
