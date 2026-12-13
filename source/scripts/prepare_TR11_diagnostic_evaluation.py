"""Bind only completed endpoint bytes to the fixed400+400BO3 diagnosis."""
import argparse
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from scripts.prepare_ppo_evaluation import bind_config
from ptcg_lab.stage_control import validate_stage_job

p=argparse.ArgumentParser();p.add_argument('--spec',required=True);a=p.parse_args()
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
row=s['research_stage']['hypotheses']['TR11'];assert row['status']=='started'
spec_path=ROOT/a.spec;endpoint=read_json(spec_path);run=ROOT/'runs'/endpoint['training_run_id']
m=read_json(run/'metrics.json');assert run.name in row['run_ids'] and m['complete']
assert m['new_actual_unique_PPO_decisions']>=16384 and m['model_sha256']==endpoint['model_sha256']
assert sha256(ROOT/endpoint['path']/'model.pt')==endpoint['model_sha256']
plan=read_json(ROOT/row['preregistration_path']);protocol_ref=plan['protocol']
assert sha256(ROOT/protocol_ref['path'])==protocol_ref['sha256']
protocol=read_json(ROOT/protocol_ref['path']);e=protocol['evaluation']
assert (e['parent_series'],e['endpoint_series'],e['policy_seed'],e['bootstrap_seed'],e['bootstrap_samples'])==(400,400,231101,231102,20000)
parent_path=ROOT/'agents/learned/tr10-monte-carlo-hdd2/spec.json';parent=read_json(parent_path)
assert parent['model_sha256']=='ad6a7a9f89f7df0c38e8dfd9b20062df487bb07bf25cf504c20c4b983c41db66'
assert sha256(ROOT/parent['path']/'model.pt')==parent['model_sha256']
fixed=copy.deepcopy(read_json(ROOT/'configs/training/tr11_continuous_basic_learning.json')['league']['fixed_opponents'][0])
assert fixed['id']=='ppo'
for name,digest in fixed['files'].items():assert sha256(ROOT/fixed['path']/name.replace('\\','/'))==digest
cfg={'project_path':str(ROOT),'job_kind':'evaluation','hypothesis_id':'TR11','workers':8,
    'maximum_attempts':1,'series_count':800,'policy_seed':231101,'bootstrap_seed':231102,
    'bootstrap_samples':20000,'save_all_replays':True,'stop_on_internal_fallback':True,
    'evaluation_stage':'basic_learning_diagnostic','training_run_id':run.name,
    'endpoint_spec_sha256':sha256(spec_path),'parent_spec_sha256':sha256(parent_path),'protocol':protocol_ref,
    'primary_change':'Only the completed additional-PPO endpoint versus full inherited parent on the same frozen legal PPO opponent.',
    'success_criteria':'Exactly400 fresh completeBO3 per arm,200/200seats each; gain>=0.05 andCI95lower>0. Diagnostic only, no champion promotion.',
    'matchups':[{'cell_id':'parent-vs-ppo','series_count':400,'candidate':parent,'reference':fixed},
        {'cell_id':'endpoint-vs-ppo','series_count':400,'candidate':endpoint,'reference':fixed}],
    'promotion_eligible':False,'native_seed_exposed':False,'policy_seed_scope':'policy RNG only; fresh unpaired native completeBO3'}
dest=ROOT/'configs/evaluation/tr11_basic_learning_diagnostic.json'
bind_config(s,'TR11',cfg,dest,'Resolve only completed endpoint into exact predeclared400+400BO3; unchanged opponent, counts, bootstrap, seeds and no extension.')
smoke=copy.deepcopy(cfg);smoke.update(hypothesis_id='TR11_SMOKE',budget_hypothesis_id='TR11',series_count=50,
    policy_seed=230001,evaluation_stage='engineering_smoke',
    success_criteria='50 completeBO3,25/25seats, no invalid/error/timeout/internalfallback; reliability only, score cannot select candidate.')
smoke['matchups']=[copy.deepcopy(cfg['matchups'][1])];smoke['matchups'][0]['series_count']=50
cp=ROOT/'configs/evaluation/tr11_basic_learning_smoke.json';pr=ROOT/'research/autonomy/preregistrations/TR11_SMOKE.json'
assert not cp.exists() and not pr.exists();atomic_json(cp,smoke)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':'TR11_SMOKE','research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'requested_wall_seconds_max':1800,'allowed_job_kinds':['evaluation'],
    'config_hashes':[canonical_hash(smoke)],'policy_seed_range_disjoint_from_diagnostic':True,
    'scope':'Reliability only; no score-driven selection or tuning.'})
s['research_stage']['engineering_tasks']['TR11_SMOKE']={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),s,True,False)
validate_stage_job(ROOT,smoke,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
atomic_json(sp,s);print({'smoke':cp.relative_to(ROOT).as_posix(),'diagnostic':dest.relative_to(ROOT).as_posix(),
    'series':800,'per_arm':400,'seats_per_arm':[200,200],'promotion_eligible':False})
