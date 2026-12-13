"""Stream only the original reserved500 sources locally; no model or replay parsing."""
from pathlib import Path
import argparse,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.freeze_PB2_main_scheme import ref

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    s=read_json(ROOT/'research/autonomy/state.json');ph=s['forward_phases']['PB2']
    assert ph['offline_test_semantic_inspection_started'] and all(ph['arms'][r]['training_finished'] for r in ['BC','C','D'])
    reserved=ph['offline_test_reservation'];assert sha256(ROOT/reserved['path'])==reserved['sha256']
    episodes=read_json(ROOT/reserved['path'])['episodes'];assert len(episodes)==500
    policy=read_json(ROOT/'research/autonomy/policy.json');remaining=int((64-s['budget_used']['raw_replay_download_gib'])*2**30)
    assert policy['budget']['raw_replay_download_gib_max']==64 and remaining>0
    config={'episodes':episodes,'connections':1,'attempts_per_file_max':3,'minimum_request_interval_seconds':3,
      'raw_download_charge_limit_bytes':min(remaining,3*sum(int(r['size_bytes']) for r in episodes))}
    cp=run/'test-download-config.json';atomic_json(cp,config)
    env=dict(os.environ,PTCG_PB1_PROJECT_ROOT=str(ROOT),PTCG_PB1_DEADLINE=os.environ['PTCG_PB2_DEADLINE'])
    with (run/'download-stdout.log').open('wb') as out,(run/'download-stderr.log').open('wb') as err:
        result=subprocess.run([r'C:\Anaconda\python.exe','-B','scripts/pb2_test_download_core.py','--config',str(cp),'--output',str(run)],
           cwd=ROOT,env=env,stdout=out,stderr=err,timeout=max(1,float(os.environ['PTCG_PB2_DEADLINE'])-time.time()-60))
    ledger=read_json(run/'download-accounting.json');ids={str(r['episode_id']) for r in ledger['complete_files']}
    assert ids.issubset({str(r['episode_id']) for r in episodes})
    atomic_json(run/'metrics.json',{'at':utcnow(),'complete':True,'fixed_download_pass_finished':True,
       'all500_downloaded':len(ids)==500,'original_download_exit_code':result.returncode,'raw_bytes_charged':ledger['raw_bytes_charged'],
       'download_ledger':ref(run/'download-accounting.json'),'downloaded':len(ids),'requested':500,
       'all_missing_failed_or_deferred_sources_will_remain_in_the500_audit':True,'model_or_optimizer_steps':0,
       'local_model_workers':0,'reserved_actions_parsed':False})
    print({'downloaded':len(ids),'fixed_requested':500,'original_download_exit_code':result.returncode},flush=True)

if __name__=='__main__':main()
