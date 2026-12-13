"""Fresh full-hash, read-only original production input coverage audit."""
import sys,time,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('baseline');r.live();r.guard()
from ptcg_lab.tr16_source import read_full
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr17_policy_extensions import complete_sequences
rows=[]
for arm in ('A','B'):
 started=time.monotonic();spec,source=r.input_source(arm)
 value,point,mapping=read_full(source,source.name,spec['epoch'],spec['index_sha256'])
 decisions=[];shards=[]
 for logical,ref in sorted(mapping.items()):
  if not logical.startswith('rollouts/'):continue
  r.guard();path=source/ref['path']
  # read_full already independently checks the complete graph; recheck each
  # payload actually loaded and validate whole BO3 before enumerating it.
  if r.sha(path)!=ref['sha256']:raise ValueError('Original trajectory changed')
  data=torch.load(path,map_location='cpu',weights_only=False)
  if data['policy_version']!=value['version']:continue
  if data['summary']['statuses']!=['DONE','DONE']:raise ValueError('Incomplete native BO3')
  decisions.extend(data['decisions']);shards.append({'logical':logical,'object':ref,'decisions':len(data['decisions']),'series_id':data['series_id']})
 if arm=='B':games=complete_sequences(decisions)
 else:
  games=[];current=[]
  for i,d in enumerate(decisions):
   current.append(i)
   if d['terminal']:games.append(current);current=[]
  if current:raise ValueError('Partial A game')
 row={'arm':arm,'run_id':source.name,'version':value['version'],'model_revision':value.get('model_state_revision'),
  'full_semantic_sha256':value['state_semantic_sha256'],'partial_ppo':None if value.get('partial_ppo') is None else {k:value['partial_ppo'].get(k) for k in ['positive_optimizer_steps','epoch','offset','decision_count']},
  'decisions':len(decisions),'complete_BO3':len(shards),'complete_games':len(games),'longest_game':max(map(len,games)),
  'conditional_steps':sum(len(d['steps']) for d in decisions),'overflow_steps':sum(s['n']>63 for d in decisions for s in d['steps']),
  'multiselect_decisions':sum(len(d['steps'])>1 for d in decisions),'seats':sorted({d['learner_seat'] for d in decisions}),
  'all_graph_unique_objects':len({x['sha256'] for x in point['references']}),'graph_bytes':sum(x['bytes'] for x in point['references']),
  'league_snapshots':len(value['league']['snapshots']),'mapping':mapping,'shards':shards,'input_semantic_sha256':semantic_digest(decisions),
  'source_engine_paths':{'env_meta':[(str(p.relative_to(source)),p.read_text()[:1024]) for p in source.glob('*engine*.json') if p.stat().st_size<65536]},
  'wall_seconds':time.monotonic()-started}
 rows.append(row);r.write_summary({'status':'RUNNING','rows':rows});print(json.dumps({k:v for k,v in row.items() if k not in ('mapping','shards','source_engine_paths')}),flush=True)
 del decisions,value
r.write_summary({'status':'PASS','rows':rows,'actual_original_full_hash_semantic_restore':True,'read_only_original_data':True})
