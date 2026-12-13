from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_stage_job
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
name='TR11_LOCAL_COLD_LEAGUE_CHECK';assert name not in s['research_stage']['engineering_tasks']
previous=read_json(ROOT/'configs/tr11-basic-learning-3CPU-authorized-window.json')
inv=previous['verified_parent_archive_inventory']['path']
training=previous['training_config_template'];league='runs/20261027T094058Z_tr10-original-second-actual-counter_2063d8/remote-results/league.json'
c={'project_path':str(ROOT),'job_kind':'compact_audit','audit_variant':'continuous_league_readiness',
    'hypothesis_id':name,'budget_hypothesis_id':'TR11','workers':1,'maximum_attempts':1,'engineering_only':True,
    'no_training_updates':True,'model_selection_forbidden':True,'inventory_path':inv,
    'training_template':training,'parent_league_path':league,
    'input_evidence':{p:sha256(ROOT/p) for p in [inv,training,league]},
    'primary_change':'Reconstruct exact full parent and construct actual League plus fixed PublicRuleAgent on CPU after POSIX path repair.',
    'success_criteria':'127model/97optimizer preserved; all6history and17fixedopponent file hashes pass; actual League/agent initialization, no games/PPO/GPU.'}
cp=ROOT/'configs/tr11-local-cold-league-check.json';pr=ROOT/'research/autonomy/preregistrations'/f'{name}.json'
assert not cp.exists() and not pr.exists();atomic_json(cp,c)
atomic_json(pr,{'at':utcnow(),'hypothesis_id':name,'research':False,'final':False,'diagnostic':False,
    'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['compact_audit'],'requested_wall_seconds_max':180,
    'config_hashes':[canonical_hash(c)]})
s['research_stage']['engineering_tasks'][name]={'status':'registered','diagnostic':False,'run_ids':[],
    'preregistration_path':pr.relative_to(ROOT).as_posix(),'preregistration_sha256':sha256(pr)}
validate_stage_job(ROOT,c,read_json(ROOT/'research/autonomy/policy.json'),s,False,False)
atomic_json(sp,s);print(cp.relative_to(ROOT).as_posix())
