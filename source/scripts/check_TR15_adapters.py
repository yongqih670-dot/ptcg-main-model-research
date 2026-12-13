"""Focused preflight for new selfplay boundaries and immutable training settings."""
from pathlib import Path
import copy,os,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.tr15_prepare import validate_training
from ptcg_lab.tr15_selfplay import SelfPlayLeague,WEIGHTS
from ptcg_lab.tr15_scope import validate_remote,AUTH,TARGET
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
out=D/'adapter-tests'/str(time.time_ns());out.mkdir(parents=True)
previous=read_json(R/'research/autonomy/TR14-training-frozen.json');new=read_json(R/'research/autonomy/TR15-training-frozen.json')
validate_training(new,previous)
for field in ['seed','ppo','league']:
    bad=copy.deepcopy(new)
    if field=='seed':bad['seed']+=1
    elif field=='ppo':bad['ppo']['actor_learning_rate']*=2
    else:bad['league']['weights']={'fixed_diverse':1.}
    try:validate_training(bad,previous)
    except ValueError:pass
    else:raise AssertionError('Unapproved '+field+' change accepted')
class Tiny(torch.nn.Module):
    def __init__(self):super().__init__();self.p=torch.nn.Parameter(torch.ones(2))
    def freeze_tables(self):pass
config=copy.deepcopy(new['league']);config['fixed_opponents']=[];config.pop('retained_history',None)
model=Tiny()
def seed(folder):
    (folder/'league').mkdir(parents=True);entries=[]
    for version in (40,41):
        path=folder/'league'/f'learner-{version:04d}.pt';atomic_torch_save(path,model.state_dict(),replace=False)
        entries.append({'id':f'learner-{version:04d}','version':version,'path':path.relative_to(folder).as_posix(),'sha256':sha256(path)})
    atomic_json(folder/'league.json',{'snapshots':entries,'fixed_training_results':{},'weights':previous['league']['weights']})
    return entries
complete=out/'complete';entries=seed(complete)
league=SelfPlayLeague(R,complete,config,model,None,[],opponent_template=model);league.freeze(41)
opponent,assignment=league.select(0,1);old=copy.deepcopy(opponent.model.state_dict());oldsha=assignment['opponent_snapshot_sha256']
with torch.no_grad():model.p.add_(.2)
assert torch.equal(old['p'],opponent.model.state_dict()['p']) and sha256(complete/entries[-1]['path'])==oldsha
league.freeze(42);assert league.entries[-1]['sha256']!=oldsha and league.entries[-1]['version']==42
assert read_json(complete/'league.json')['weights']==WEIGHTS
partial=out/'partial';seed(partial)
with torch.no_grad():model.p.add_(.1)
league=SelfPlayLeague(R,partial,config,model,None,[],opponent_template=model,partial_in_progress=True);league.freeze(41)
assert league.events[-1]['event']=='partial_restore_adopt_preupdate_opponent'
scope={'authorization':AUTH,'absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
       'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'execution_limit_seconds':5400}
validate_remote(scope,'derived_scientific','TR15')
try:validate_remote(scope,'derived_scientific','TR14')
except ValueError:pass
else:raise AssertionError('Old phase accepted')
atomic_json(D/'ADAPTER_PREFLIGHT.json',{'at':utcnow(),'complete':True,'unchanged_PPO_seed_and_nonweight_league_guard':True,
    'frozen_opponent_immutable_during_live_update':True,'refresh_only_on_full_version':True,'partial_adoption_retains_preupdate_opponent':True,
    'legacy_phase_ticket_rejected':True,'artifact_directory':out.relative_to(R).as_posix(),
    'actual_GPU_native_proof_still_required':True})
print('TR15 adapter boundaries passed; actual native/GPU gate remains mandatory')
