"""Versioned minimal snapshot; preserves all v1 delivery bytes."""
import ast,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
V1=ROOT.parents[1]
PROJECT=V1.parents[2]
RUN=PROJECT/'runs/20261106T023603Z_tr17-b-science-006_fd494d'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def main():
 if (ROOT/'SOURCE_AUDIT.json').exists():raise ValueError('Snapshot already frozen')
 manifest=json.loads((RUN/'source-manifest.json').read_text('utf-8-sig'))
 original=json.loads((V1/'DELIVERY.json').read_text('utf-8'))
 assert sha(V1/'DELIVERY.json')=='53f9d5807ab247643ad04c74b5f20a6574915744c0059e9e4bea2f7f87889380'
 for r in original['files']:assert sha(V1/r['path'])==r['sha256'],r['path']
 wanted={r['path'] for r in json.loads((V1/'SOURCE_AUDIT.json').read_text('utf-8'))['files']}
 pending=['ptcg_lab/'+n+'.py' for n in ['framework_v2_training','training_control','rl_journal','archive_state','archive_prefix','server_workspace','phase_timing']]
 while pending:
  name=pending.pop()
  if name in wanted:continue
  wanted.add(name);tree=ast.parse((RUN/'source'/name).read_text('utf-8-sig'))
  for node in tree.body:
   if isinstance(node,ast.ImportFrom) and node.level:
    parent=Path(name).parent
    for _ in range(node.level-1):parent=parent.parent
    for module in ([node.module] if node.module else [a.name for a in node.names]):
     dep=parent/(module.replace('.','/')+'.py')
     if (RUN/'source'/dep).is_file():pending.append(dep.as_posix())
 files=[]
 for name in sorted(wanted):
  source=RUN/'source'/name;digest=sha(source)
  assert digest==manifest.get(name.replace('/','\\'),manifest.get(name)),name
  for variant in ('baseline','candidate'):
   src=V1/variant/name
   if not src.exists():src=source
   target=ROOT/variant/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(src.read_bytes())
  files.append({'path':name,'accepted_snapshot_sha256':digest,'working_sha256':sha(PROJECT/name),'drift':sha(PROJECT/name)!=digest})
 new=ROOT/'candidate/ptcg_lab/tr17_action_plan.py';new.write_bytes((V1/'candidate/ptcg_lab/tr17_action_plan.py').read_bytes())
 for n in ('fixtures.py','test_candidate.py','worker.py'):
  target=ROOT/'tests'/n;target.parent.mkdir(exist_ok=True);target.write_bytes((V1/'tests'/n).read_bytes())
 for n in ('local_checks.py','acceptance_runner.py'):
  target=ROOT/'benchmarks'/n;target.parent.mkdir(exist_ok=True);target.write_bytes((V1/'benchmarks'/n).read_bytes())
 control=[]
 for name in ['scripts/run_experiment.py','scripts/run_TR17_registered_case.py','ptcg_lab/tr17_scope.py','ptcg_lab/framework_v2_scope.py','ptcg_lab/tr17_server.py']:
  p=PROJECT/name;t=ROOT/'interfaces/observed_sources'/name;t.parent.mkdir(parents=True,exist_ok=True);t.write_bytes(p.read_bytes())
  control.append({'path':name,'sha256':sha(p),'status':'READ_ONLY_INTERFACE_OBSERVATION_NOT_NEW_ACCEPTANCE'})
 save(ROOT/'SOURCE_AUDIT.json',{'parent_delivery_sha256':sha(V1/'DELIVERY.json'),'run':RUN.name,'files':files,'controller_interface':control,'no_original_files_modified':True})
 save(ROOT/'AUTHORITY.json',{'at':'2026-11-06T09:04:00+00:00','source_thread':'00000000-0000-0000-0000-f5b876dac6be',
  'user_text':'那就继续让主对话继续完成大部分的框架优化任务。','scope':'Versioned isolated implementation, actual-interface adapter and bounded synthetic checks; no SSH/GPU/real jobs/science/production mutations.',
  'parent_task_spec_sha256':sha(V1/'TASK_SPEC.json'),'previous_CPU_seconds_preserved':1440,'previous_test_seconds':24.157000000064727,
  'cumulative_test_limit_seconds':1800,'new_limits_or_controller_authority':False})
 print(json.dumps({'copied_sources':len(files),'v1_inventory_verified':len(original['files']),'drift':[x['path'] for x in files if x['drift']]}))
if __name__=='__main__':main()
