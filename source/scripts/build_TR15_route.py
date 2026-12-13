"""Prospective self-play phase adapters plus the exact delivered v3 cache code."""
from pathlib import Path
import sys,ast
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=ROOT/'research/autonomy/activations/TR15-selfplay-100000-20261101';V=ROOT/'research/framework_optimization/v3_tr13'
auth=read_json(D/'authority-reference.json')
def preserve(p):
 target=D/'before-sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists():target.write_bytes(p.read_bytes())
for name in ['archive_outbox','framework_v2_training','training_control','framework_v3_runtime','framework_v3_admission','framework_v3_exit']:
 target=ROOT/'ptcg_lab'/(name+'.py')
 if target.exists():preserve(target)
 target.write_bytes((V/'candidate/ptcg_lab'/(name+'.py')).read_bytes())
for mod in ['scope','prepare','source','acceptance_reuse','archive_audit','analysis','cold_recovery','parent_check']:
 old=ROOT/'ptcg_lab'/('tr14_'+mod+'.py');new=ROOT/'ptcg_lab'/('tr15_'+mod+'.py');assert not new.exists()
 s=old.read_text(encoding='utf-8-sig').replace('TR14','TR15').replace('tr14_','tr15_').replace('206957','307037').replace('306957','407037')
 if mod=='scope':
  a=s.index('AUTH={');b=s.index('\nBASE=',a);s=s[:a]+'AUTH='+repr(auth)+s[b:]
 if mod=='acceptance_reuse':
  a=s.index('AUTH={');b=s.index('\nCORE=',a);s=s[:a]+'AUTH='+repr(auth)+s[b:]
 if mod in ['source','prepare','cold_recovery']:s=s.replace("['TR15_runtime_scope']","['TR13_runtime_scope']")
 if mod=='source':s=s.replace('continuous_parent_PPO_updates=28','continuous_parent_PPO_updates=41')
 if mod=='archive_audit':s=s.replace("value['updates'][:28]","value['updates'][:41]").replace("last['updates'][28:]","last['updates'][41:]").replace("last['updates'][:28]","last['updates'][:41]").replace('Historical28','Historical41')
 if mod=='parent_check':s=s.replace("point['cursor']['version']==28","point['cursor']['version']==41").replace("len(state['updates'])==28","len(state['updates'])==41").replace("state['version']==28","state['version']==41").replace('scientific_parent_updates=28','scientific_parent_updates=41')
 new.write_text(s,encoding='utf-8')
old=ROOT/'ptcg_lab/tr14_train.py';new=ROOT/'ptcg_lab/tr15_train.py';assert not new.exists()
s=old.read_text(encoding='utf-8-sig').replace('TR14','TR15').replace('307037','307037').replace('206957','307037').replace('306957','407037')
s=s.replace('from .rl_league import League','from .tr15_selfplay import SelfPlayLeague as League')
s=s.replace("opponent_template=sampler if sampling_device=='cpu' else None)","opponent_template=sampler if sampling_device=='cpu' else None,partial_in_progress=partial is not None)")
s=s.replace('    shutdown=CooperativeShutdown()','    shutdown=CooperativeShutdown()\n    from .tr15_framework import admitted_switches\n    switches=admitted_switches(config,Path(output))\n    from .framework_v3_runtime import ProgressPublisher\n    progress_publish=ProgressPublisher(atomic_json) if switches["progress_coalescing"] else atomic_json')
s=s.replace("lambda stage,**kw:atomic_json(output/'progress.json',{'at':utcnow(),'stage':stage,**kw}))", "lambda stage,**kw:progress_publish(output/'progress.json',{'at':utcnow(),'stage':stage,**kw}),optimizations=switches)")
s=s.replace('ArchiveOutbox(output,output.name,lease_epoch)','ArchiveOutbox(output,output.name,lease_epoch,optimizations=switches)')
s=s.replace("retained_bytes=config.get('readonly_retained_bytes',0))","retained_bytes=config.get('readonly_retained_bytes',0),optimizations=switches)")
s=s.replace("        atomic_json(output/'progress.json',{'at':utcnow(),'stage':stage,'version':version", "        progress_publish(output/'progress.json',{'at':utcnow(),'stage':stage,'version':version")
s=s.replace('        engine.close();backend.close()','        if hasattr(progress_publish,"flush"):progress_publish.flush()\n        engine.close();backend.close()')
new.write_text(s,encoding='utf-8')
def calls(p):
 tree=ast.parse(p.read_text(encoding='utf-8-sig'));names={'ppo_step','gae','collect_series','optimizer_for','load_full_actor'}
 return [ast.dump(n,include_attributes=False) for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in names]
assert calls(old)==calls(new)
atomic_json(D/'SCIENTIFIC_AND_FRAMEWORK_DIFFERENCE.json',{'at':utcnow(),'authority':auth,'PPO_GAE_collector_optimizer_actor_calls_unchanged':True,
 'scientific_change':'training opponent weights fixed_diverse1 -> latest_frozen_learner1; frozen throughout BO3 and refreshed only after full PPO commit',
 'opponent_action_mode':'existing accepted FrozenOpponent greedy=True; learner sampling/PPO unchanged',
 'parent_unique':307037,'parent_updates':41,'absolute_target':407037,
 'delivered_switches':read_json(D/'DELIVERY_VERIFIED.json')['candidate_switches'],
 'capacity_transaction_remains_false':True,'AMP_disabled_and_precision_unchanged':True,'old_driver_SHA256':sha256(old),'new_driver_SHA256':sha256(new),
 'mandatory_remaining':'Actual latest CPU state, actual server v3/native/GPU partial PPO fresh-process recovery and selfplay adoption/refresh/restore; no scientific launch before pass'})
print('TR15/v3 prospective code generated; original numerical calls and accepted optimization switches preserved')
