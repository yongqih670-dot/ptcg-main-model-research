"""CPU-only forward support inside the already approved cumulative CPU cap."""
import ast,datetime,hashlib,json,pathlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];OLD=ROOT.parent/'v10_20261108_GPU4_B4_tail_repair'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 sealed=read(OLD/'FINAL_ACCEPTANCE.json');assert sealed['status']=='INVALID_RSS_PROCESS_EXIT_RACE_FULLY_ARCHIVED'
 for path in OLD.rglob('*.py'):
  rel=path.relative_to(OLD)
  if any(x in rel.parts for x in ['reports','__pycache__']):continue
  dest=ROOT/rel;dest.parent.mkdir(parents=True,exist_ok=True);data=path.read_bytes()
  if len(rel.parts)==1:data=data.replace(b'framework-v10-',b'framework-v11-').replace(b'PTCG_V10_READONLY_AUTHENTICATED_READY',b'PTCG_V11_READONLY_AUTHENTICATED_READY')
  dest.write_bytes(data)
 for n in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','FORWARD_BENCHMARK_AUTHORITY.json','GPU_SHARED_AUTHORITY.json','GPU_SHARED_PROPOSAL.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:(ROOT/n).write_bytes((OLD/n).read_bytes())
 for n in ['checkpoint_watchdog.py','full_worker.py','idle_gpu_sensor.py','process_exit_guard.py']:(ROOT/n).write_bytes((OLD/'reports/inactive-process-exit-repair'/n).read_bytes())
 (ROOT/'original_checkpoint_watchdog.py').write_bytes((OLD/'checkpoint_watchdog.py').read_bytes())
 # Adopt the already tested CPU-only transport repair that derives runtime
 # AFTER source delivery without changing the fixed whole1800s deadline.
 remote=(OLD/'reports/CPU_ARCHIVAL_REPAIR/remote_job.py').read_text(encoding='utf-8').replace('framework-v10-','framework-v11-')
 remote=remote.replace("P['worker']=='capacity_scope_worker.py'", "P['worker']=='rss_exit_accept_worker.py'")
 # Restore exact old actual authority dictionaries: the authority is a CPU
 # support reference only; it grants no new GPU slot in this namespace.
 auth=read(OLD/'FORWARD_BENCHMARK_AUTHORITY.json');shared=read(OLD/'GPU_SHARED_AUTHORITY.json')
 required={k:v for k,v in auth.items() if k not in ['source_kind','question_item_id','direct_user_question','direct_user_reply','recorded_at','parent_authority_sha256']}
 exact={k:v for k,v in shared.items() if k not in ['question_item_id','direct_user_question','direct_user_reply','recorded_at']}
 def replace_function_source(text,name,var,value):
  tree=ast.parse(text);node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
  assign=next(x for x in node.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==var for t in x.targets));assign.value=ast.parse(repr(value),mode='eval').body
  lines=text.splitlines(keepends=True);lines[node.lineno-1:node.end_lineno]=[ast.unparse(node)+'\n'];return ''.join(lines)
 remote=replace_function_source(remote,'validate_authority','required',required)
 remote=replace_function_source(remote,'validate_authorization','exact',exact)
 ast.parse(remote);(ROOT/'remote_job.py').write_text(remote,encoding='utf-8')
 for n,name,var,value in [('ticket_scope.py','validate_authority','required',required),('shared_gpu_policy.py','validate_authorization','exact',exact)]:
  p=ROOT/n;p.write_text(replace_function_source(p.read_text(encoding='utf-8'),name,var,value),encoding='utf-8')
 local=(ROOT/'run_job.py').read_text(encoding='utf-8')
 local=local.replace(" if a.qualification:"," if a.kind!='CPU':raise ValueError('No new GPU authority: necessary CPU support only')\n if a.qualification:",1)
 local=local.replace("a.worker=='capacity_scope_worker.py'", "a.worker=='rss_exit_accept_worker.py'")
 ast.parse(local);(ROOT/'run_job.py').write_text(local,encoding='utf-8')
 ref={'latest_closed_revision':{'path':OLD.relative_to(PROJECT).as_posix(),'sources':{n:sha(OLD/n) for n in ['FINAL_ACCEPTANCE.json','reports/FINAL_ARCHIVE.json','reports/FINAL_COST_LEDGER.json','reports/FROZEN_PROTOCOL_INVALIDATION.json','PERFORMANCE_PROTOCOL.json','FORWARD_BENCHMARK_AUTHORITY.json']},'cumulative_pending_hours':sealed['cumulative_pending_hours']},'scientific_budget_used_at_parent_seal':read(PROJECT/'research/autonomy/state.json')['budget_used'],'V10_CPU_seconds_already_charged':read(OLD/'reports/FINAL_COST_LEDGER.json')['this_revision_hours']['CPU']*3600,'original_V10_CPU_seconds_max':16200,'original_project_CPU_cap78_unchanged':True,'new_GPU_authority':False}
 (ROOT/'PARENT_REFERENCE.json').write_text(json.dumps(ref,indent=2),encoding='utf-8')
 for p in ROOT.rglob('*.py'):
  if not any(x in p.relative_to(ROOT).parts for x in ['reports','__pycache__']):ast.parse(p.read_bytes())
 (ROOT/'reports/CPU_SUPPORT_AUTHORITY_REFERENCE.json').write_text(json.dumps({'status':'NECESSARY_CPU_SUPPORT_WITHIN_ORIGINAL_CUMULATIVE_4_5H','old_direct_authority_sha256':sha(OLD/'FORWARD_BENCHMARK_AUTHORITY.json'),'new_GPU_authority':False,'new_scientific_training':False,'CPU_seconds_remaining_before_support':16200-ref['V10_CPU_seconds_already_charged'],'original_failed_GPU_and_all_fees_preserved':True},indent=2),encoding='utf-8')
 (ROOT/'reports/preparation-bootstrap.json').write_text(json.dumps({'aggregation_id':'framework-v11-CPU-support-bootstrap','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},indent=2),encoding='utf-8')
 print(json.dumps({'status':'CPU_ONLY_SUPPORT_PREPARED','GPU_authority':False,'CPU_seconds_remaining_before_support':16200-ref['V10_CPU_seconds_already_charged']}))
if __name__=='__main__':main()
