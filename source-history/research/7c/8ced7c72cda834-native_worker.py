"""Actual native BO3s; baseline/candidate consume each identical public view.

Predetermined latest/history opponents and opposite learner seats are an
engineering coverage probe, not a scientific league-mixture or strength run.
"""
import argparse,copy,hashlib,importlib,json,os,sys,time,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('arm',choices=['A','B']);a=p.parse_args()
torch=r.bind('baseline');r.live();r.guard();import real_inputs
from ptcg_lab import tr17_rl_core as core
from ptcg_lab.tr17_sampling import cpu_replica,CPUActorRNG
from ptcg_lab.tr17_collector import Engine,collect_series
from ptcg_lab.tr17_league import FrozenOpponent
from ptcg_lab.tr17_gpu_checks import error
from ptcg_lab.framework_v2_training import semantic_digest
spec,source,value,point,mapping,original,shards=real_inputs.load(a.arm)
net,opt,features,meta=real_inputs.model(a.arm,'baseline',source,spec,value,'cpu');del opt,original
sampler=cpu_replica(net);candidate=copy.deepcopy(sampler)
pkg=types.ModuleType('candidate');pkg.__path__=[str(r.ROOT/'candidate/ptcg_lab')];sys.modules['candidate']=pkg
candidate_core=importlib.import_module('candidate.tr17_rl_core');candidate_sampling=importlib.import_module('candidate.tr17_sampling')
switches=importlib.import_module('candidate.tr17_candidate_switches');switches.install_model(candidate,{'framework_candidate_switches':dict.fromkeys(switches.NAMES,True)})
seed=value['cpu_sampler_rng'];stream=CPUActorRNG(seed);other=candidate_sampling.CPUActorRNG(seed)
config=spec['config'];bundle=source/'control'/config['bundle_path'];agent_spec=json.loads((bundle/'spec.json').read_text())
deck=list(map(int,(bundle/'deck.csv').read_text(encoding='utf-8-sig').split()));out=r.ROOT/'native';out.mkdir()
os.environ.update(PTCG_PROJECT_ROOT=str(r.PROJECT),PTCG_PROJECT_ID=r.TICKET['project_id'],PTCG_JOB_DEADLINE_UNIX=str(r.TICKET['deadline_unix']),PTCG_ENGINE_MANIFEST_PATH=str(source/'engine-manifest.json'))
engine=Engine(r.PROJECT,r.ROOT/'baseline',out/'engine.log',config['engine_manifest_sha256'])
transcript=(out/'public-native-transcript.jsonl').open('w');original_read=engine.read;original_send=engine.send
def read():
 message=original_read();transcript.write(json.dumps({'direction':'from_native','value':message},separators=(',',':'))+'\n');return message
def send(message):
 transcript.write(json.dumps({'direction':'to_native','value':message},separators=(',',':'))+'\n');original_send(message)
engine.read=read;engine.send=send
last_tracker=None;candidate_tracker=None;calls=0;decisions=0;maximum_error=0.;last_guard=0
def guard():
 global last_guard
 if time.monotonic()-last_guard>2:r.guard(60);last_guard=time.monotonic()
def choose(model,features,observation,tracker,forced_run,greedy):
 global last_tracker,candidate_tracker,calls,decisions,maximum_error
 guard()
 if tracker is not last_tracker:candidate_tracker=features.Tracker(deck);last_tracker=tracker
 candidate_tracker.update(observation)
 action,d=stream.choose(model,features,observation,tracker,forced_run,greedy)
 poisoned=copy.deepcopy(observation);poisoned.update(oracle={'future_winner':99},future={'opponent_hand':[999999]},rewards=[999,-999])
 action2,e=other.choose(candidate,features,poisoned,candidate_tracker,forced_run,greedy)
 if action!=action2:raise ValueError('Same actual native input caused a different action')
 delta=error(d,e);maximum_error=max(maximum_error,delta)
 if delta!=0 or not torch.equal(stream.state(),other.state()):raise ValueError('CPU action/hidden/complete RNG differs')
 hidden=getattr(tracker,'_policy_memory',None);other_hidden=getattr(candidate_tracker,'_policy_memory',None)
 if (hidden is None)!=(other_hidden is None) or hidden is not None and error(hidden,other_hidden)!=0:raise ValueError('Player/game hidden state differs')
 calls+=1;decisions+=int(d is not None)
 return action,d
rows=[]
try:
 entries=value['league']['snapshots']
 for seat,entry in enumerate([entries[-1],entries[-2]]):
  guard();ref=mapping[entry['path']]
  if r.sha(source/ref['path'])!=entry['sha256']:raise ValueError('Actual latest/history opponent changed')
  opponent_model=copy.deepcopy(sampler);opponent_model.load_state_dict(torch.load(source/ref['path'],map_location='cpu',weights_only=True));opponent_model.freeze_tables()
  opponent=FrozenOpponent(opponent_model,features,deck,dict(entry))
  start=time.monotonic();trajectories,summary=collect_series(engine,sampler,features,deck,opponent,seat,seat,str(value['version']),control=guard,actor_chooser=choose)
  for g in trajectories:
   for d in g['decisions']:d['decision_namespace']='framework-v4-native-'+a.arm
  path=out/f'complete-BO3-{seat}.pt';torch.save({'trajectories':trajectories,'summary':summary,'CPU_sampler_rng':stream.state()},path)
  rows.append({'seat':seat,'opponent':entry,'games':len(trajectories),'decisions':sum(len(g['decisions']) for g in trajectories),'status':summary['statuses'],'wall_seconds':time.monotonic()-start,'path':path.name,'sha256':r.sha(path),'full_state_semantic_sha256':semantic_digest({'sampler':sampler.state_dict(),'CPU_sampler_rng':stream.state(),'trajectories':trajectories})})
  (out/f'receipt-{seat}.json').write_text(json.dumps(rows[-1],indent=2));transcript.flush();os.fsync(transcript.fileno())
finally:engine.close();transcript.close()
r.write_summary({'status':'PASS','arm':a.arm,'actual_native_BO3':rows,'same_public_input_dual_policy_calls':calls,'nonforced_decisions':decisions,'candidate_baseline_CPU_max_error':maximum_error,'sampler_RNG_exact':True,'original_full_dimensions':meta,'raw_transcript_sha256':r.sha(out/'public-native-transcript.jsonl'),'raw_transcript_bytes':(out/'public-native-transcript.jsonl').stat().st_size,'latest_and_historical_opponents_loaded':True,'no_native_seed_pairing_claim':True,'no_strength_or_league_distribution_claim':True,'original_source_untouched':True})
