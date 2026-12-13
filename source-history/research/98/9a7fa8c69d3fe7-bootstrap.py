"""Activate only the directly approved new engineering scope; preserve parents."""
import ast,datetime,hashlib,json,pathlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
V8=ROOT.parent/'v8_20261108_idle_GPU4';V9=ROOT.parent/'v9_20261108_archive_tail_repair'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(n,x):
 p=ROOT/n;p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)
def patch(n,pairs):
 p=ROOT/n;s=p.read_text(encoding='utf-8')
 for old,new in pairs:
  if old not in s:raise ValueError('Patch anchor missing: '+n+' '+old[:80])
  s=s.replace(old,new)
 ast.parse(s);p.write_text(s,encoding='utf-8')
def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 proposal=read(V9/'reports/FORWARD_SCOPE_PROPOSAL_DRAFT.json')
 assert sha(V9/'reports/FORWARD_SCOPE_PROPOSAL_DRAFT.json')=='7f8194962dbffee5f0c924adeaa42f5794020f9fcc9336f8ff3af58ca181db57'
 assert proposal['whole_case_seconds']==10200 and proposal['new_B4_GPU_seconds_max']==40800
 assert read(V9/'FINAL_ACCEPTANCE.json')['all_originals_retained_both_sides']
 write('reports/PREPARATION_STARTED.json',{'at_unix':time.time(),'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'science_credit':0})
 for p in V8.rglob('*.py'):
  rel=p.relative_to(V8)
  if any(x in rel.parts for x in ('reports','__pycache__')):continue
  q=ROOT/rel;q.parent.mkdir(parents=True,exist_ok=True)
  data=p.read_bytes()
  if len(rel.parts)==1:
   data=data.replace(b'framework-v8-',b'framework-v10-').replace(b'PTCG_V8_READONLY_AUTHENTICATED_READY',b'PTCG_V10_READONLY_AUTHENTICATED_READY')
  q.write_bytes(data)
 for n in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:(ROOT/n).write_bytes((V8/n).read_bytes())
 # Exactly the actually CPU-accepted control repairs. No inherited math/input
 # source is rewritten; server capacity is a separately approved scalar delta.
 (ROOT/'full_worker.py').write_bytes((V9/'full_worker.py').read_bytes())
 (ROOT/'archive_controller.py').write_bytes((V9/'archive_controller.py').read_bytes())
 patch('full_worker.py',[('hard_bytes=240*2**30','hard_bytes=256*2**30')])
 patch('archive_case_worker.py',[('240*2**30','256*2**30')])
 parent=read(V8/'PARENT_REFERENCE.json')
 parent['previous_latest_closed_revision']=parent['latest_closed_revision']
 parent['latest_closed_revision']={'path':V9.relative_to(PROJECT).as_posix(),'sources':{n:sha(V9/n) for n in ['FINAL_ACCEPTANCE.json','reports/FINAL_COST_LEDGER.json','reports/FINAL_ARCHIVE.json','reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json','reports/FORWARD_SCOPE_PROPOSAL_DRAFT.json','PARENT_REFERENCE.json']},'cumulative_pending_hours':read(V9/'FINAL_ACCEPTANCE.json')['cumulative_pending_hours']}
 parent['parent_final_cost_aggregation_id']=read(V9/'reports/FINAL_COST_LEDGER.json')['aggregation_id']
 write('PARENT_REFERENCE.json',parent)
 write('APPROVED_SCOPE_DRAFT.json',proposal)
 question='收尾修复已通过真实 CPU 验收，旧轮原件与费用已封存。是否允许按新协议复用全部 A 四例，在固定空闲 GPU4 新增完整 B 四案（基线/候选/候选/基线）：每案最多170分钟、新轮最多11小时20分；仅本轮服务器容量前向改为256 GiB、项目 CPU 上限77→78小时（新轮 CPU 最多4.5小时、单作业仍≤1800秒）？全部旧失败和费用保留，15%性能、数值、800秒恢复、5秒监测新鲜度、99%覆盖率、20 GiB空闲及最终预留不变，不启动科学训练。'
 direct={'source_kind':'primary_user_reply','question_item_id':'["request_user_input_async","call_0aa2d176659b470da0f311554b6a82cd",0]','direct_user_question':question,'direct_user_reply':'允许新四案及上述前向限额（推荐）','recorded_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 required={'schema':2,'status':'AUTHORIZED_BY_DIRECT_USER','scope':'framework-v10-reuse-A4-new-complete-B4-GPU4-after-tail-repair','revision':ROOT.name,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','qualified_cases':{'A':'framework-v4-20261107T030632Z-f225d94804','B':'framework-v4-20261107T035132Z-7c9182e2fc'},'original_whole_job_seconds':7200,'new_whole_job_seconds':10200,'runtime_seconds':9960,'startup_terminal_reserve_seconds':240,'allowed_indices':list(range(4)),'allowed_arm':'B','exact_new_order':['baseline','candidate','candidate','baseline'],'scientific_credit':0,'local_hard_GiB':240,'server_hard_GiB':256,'warning_GiB':200,'physical_free_GiB':20,'RAM_admission_GiB':11,'RAM_runtime_reserve_GiB':8,'project_GPU_hours_max':184,'scoped_project_CPU_hours_max':78,'original_project_CPU_hours_max':77,'new_round_GPU_seconds_max':40800,'new_round_CPU_seconds_max':16200,'CPU_job_seconds_max':1800,'final_GPU_hours':8,'final_CPU_hours':12,'final_research_raw':6,'approved_draft_sha256':sha(V9/'reports/FORWARD_SCOPE_PROPOSAL_DRAFT.json'),'CPU_repair_acceptance_sha256':sha(V9/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json'),'old_failed_V8_protocol_sha256':sha(V8/'PERFORMANCE_PROTOCOL.json'),'no_replacement':True,'all_old_results_and_fees_retained':True,'no_scientific_training':True}
 write('FORWARD_BENCHMARK_AUTHORITY.json',{**required,**direct,'parent_authority_sha256':sha(ROOT/'AUTHORITY.json')})
 shared=read(V8/'GPU_SHARED_PROPOSAL.json')
 shared.update(status='DIRECTLY_APPROVED_NEW_ROUND_PENDING_CPU_AND_CAPACITY_GATES',scope='v10-GPU4-idle-B4-after-V8-invalid-and-V9-CPU-repair',recorded_at=direct['recorded_at'],whole_case_seconds=10200,runtime_seconds=9960,new_GPU_seconds_max=40800,new_GPU_seconds_requested_max=40800,prior_failed_GPU_seconds=9093.796,cumulative_failed_plus_new_GPU_seconds_max=49893.796,approved_draft_sha256=required['approved_draft_sha256'],local_capacity_GiB=240,server_capacity_GiB=256,project_CPU_hours_max=78,new_round_CPU_seconds_max=16200,failed_v8_protocol_sha256=sha(V8/'PERFORMANCE_PROTOCOL.json'),CPU_repair_acceptance_sha256=required['CPU_repair_acceptance_sha256'])
 shared.pop('local_server_capacity_GiB',None)
 write('GPU_SHARED_PROPOSAL.json',shared)
 exact={'schema':1,'status':'DIRECT_USER_CONFIRMED','scope':shared['scope'],'source_kind':'primary_user_reply','proposal_sha256':sha(ROOT/'GPU_SHARED_PROPOSAL.json'),'new_B_cases':4,'whole_case_seconds':10200,'new_GPU_seconds_max':40800,'new_scientific_training':False,'all_old_results_originals_and_fees_retained':True}
 write('GPU_SHARED_AUTHORITY.json',{**exact,**direct})
 # Keep the original validation functions, substituting only the exact newly
 # approved authority dictionaries and bounded numbers (also in server code).
 def replace_validator(n,name,variable,value,returns=None):
  p=ROOT/n;s=p.read_text(encoding='utf-8');tree=ast.parse(s)
  node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)
  assign=next(x for x in node.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==variable for t in x.targets))
  assign.value=ast.parse(repr(value),mode='eval').body
  if returns is not None:
   for x in ast.walk(node):
    if isinstance(x,ast.Return) and isinstance(x.value,ast.Constant) and x.value.value==8100:x.value.value=returns
  lines=s.splitlines(keepends=True);lines[node.lineno-1:node.end_lineno]=[ast.unparse(node)+'\n']
  p.write_text(''.join(lines),encoding='utf-8')
 replace_validator('ticket_scope.py','validate_authority','required',required,10200)
 replace_validator('shared_gpu_policy.py','validate_authorization','exact',exact)
 replace_validator('remote_job.py','validate_authority','required',required,10200)
 replace_validator('remote_job.py','validate_authorization','exact',exact)
 patch('ticket_scope.py',[("root.name!='v8_20261108_idle_GPU4'",f"root.name!={ROOT.name!r}"),("'runtime_seconds':7860","'runtime_seconds':9960")])
 patch('run_job.py',[
  ('maximum=7860 if','maximum=9960 if'),
  ("a.worker!='archive_case_worker.py' or a.cores!=1 or not a.interactive_archive or a.archive_case is None", "not (a.worker=='archive_case_worker.py' and a.cores==1 and a.interactive_archive and a.archive_case is not None or a.worker=='capacity_scope_worker.py' and a.cores==1 and not a.interactive_archive and a.archive_case is None and a.seconds==300)"),
  (">9+1e-9",">40800/3600+1e-9"),('aggregate9GPUhour','aggregate40800GPUsecond'),
  ("k=kind.lower();available=policy[k+'_job_wall_hours_max']-policy[k+'_job_wall_hours_reserved_final']-state['budget_used'][k+'_job_wall_hours']-previous[kind]", "from accounting import availability\n  available=availability(planning_api_version=4)[kind]"),
  ("extras=['AUTHORITY.json']", "extras=['AUTHORITY.json','FORWARD_BENCHMARK_AUTHORITY.json']"),
  ("if ticket_bounds['authority']:extras.append(ticket_bounds['authority']['path'])", "if ticket_bounds['authority'] and ticket_bounds['authority']['path'] not in extras:extras.append(ticket_bounds['authority']['path'])")])
 patch('remote_job.py',[
  ("if P['kind']=='GPU':\n shared_proposal,proposal_sha", "if P['kind'] in ('CPU','GPU'):\n shared_proposal,proposal_sha"),
  (" validate_authorization(shared_authority,proposal_sha)"," validate_authorization(shared_authority,proposal_sha)\n full_authority,_=shared_bound_json('FORWARD_BENCHMARK_AUTHORITY.json');_,parent_digest=shared_bound_json('AUTHORITY.json');validate_authority(full_authority,parent_digest)"),
  ('sum(sizes.values())+reserve>240*2**30','sum(sizes.values())+reserve>256*2**30')])
 patch('run_B_four.py',[('maximum=12*3600','maximum=16*3600'),('32400','40800'),('(4-index)*8100','(4-index)*10200'),("'7860'","'9960'"),('timeout=8160','timeout=10260')])
 patch('complete_forward_framework.py',[('maximum=20*3600','maximum=24*3600'),('seconds=12*3600+30','seconds=16*3600+30')])
 patch('performance.py',[
  ("archive=read(old/'reports/FINAL_ARCHIVE.json')", "archive=read(old/'reports/FINAL_ARCHIVE.json');original['cost_forecast']['B'].update(bounded_case_seconds=9960,end_to_end_upper_seconds=10200)"),
  ("'effective_whole_job_seconds':8100","'effective_whole_job_seconds':10200"),
  ("'forecast_new_GPU_seconds':4*8100","'forecast_new_GPU_seconds':40800"),
  ("'forecast_server_new_retained_bytes':math.ceil(1.3*4*qualified['B']['retained_bytes'])", "'forecast_server_new_retained_bytes':read(ROOT/'APPROVED_SCOPE_DRAFT.json')['complete_B4_growth_upper_bound_bytes'] if 'complete_B4_growth_upper_bound_bytes' in read(ROOT/'APPROVED_SCOPE_DRAFT.json') else read(ROOT/'reports/FRESH_B4_ADMISSION.json')['forecast_new_retained_plus_closure_bytes']"),
  ("remaining['GPU']<9 or remaining['CPU']<(5*1950+3*1850+1800)/3600", "remaining['GPU']<40800/3600-1e-9 or remaining['CPU']<3.75"),
  ("fee['charged_seconds']>8100","fee['charged_seconds']>10200")])
 # Fresh actual owned census uses the entire approved conservative growth;
 # capacity remains240 local and is256 only on the server.
 patch('admission.py',[
  ('sum(sizes)+growth<=240*2**30','sum(sizes)+growth<=256*2**30'),
  ("growth=math.ceil(1.3*remaining*original['qualification']['B']['retained_bytes'])+2**30", "growth=math.ceil((read(ROOT/'APPROVED_SCOPE_DRAFT.json')['current_projected_server_GiB']*2**30-read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['server']['total_logical_bytes']-2**30)*remaining/4)+2**30"),
  ("budget['GPU']<remaining*2.25","budget['GPU']<remaining*10200/3600-1e-9"),
  ("'original_240GiB_both_ends_and20GiB_free_preserved':True", "'local240_server256GiB_and20GiB_free_preserved':True")])
 patch('final_report.py',[("cumulative_unaggregated_prior_and_v8_hours","cumulative_unaggregated_prior_and_v10_hours")])
 patch('finalize_archives.py',[("Every original V8 CPU/measurement/archival server case; sealed V4/V5/V6/V7 originals", "Every original V10 CPU/measurement/archival server case; sealed V4/V5/V6/V7/V8/V9 originals")])
 # Copy only explicitly identified immutable evidence; no prior fees become
 # new receipts. The latest sealed cumulative aggregate is imported once.
 for src,dest in [(V9/'reports/PLANNING_CENSUS.json','V9_PLANNING_CENSUS.json'),(V9/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json','V9_CPU_TAIL_ACCEPTANCE.json'),(V9/'reports/CPU_TAIL_CONTROL_REGRESSIONS.json','V9_CPU_REGRESSIONS.json'),(V9/'FINAL_ACCEPTANCE.json','V9_FINAL_ACCEPTANCE.json'),(V8/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json','V8_XML_ACTUAL_CPU.json'),(V8/'reports/PREINITIALIZE_CPU_ACCEPTANCE.json','V8_PREINITIALIZE_CPU.json'),(V8/'reports/PREINITIALIZE_REAL_READONLY_ACCEPTANCE.json','V8_PREINITIALIZE_REAL.json'),(V8/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json','V8_TERMINAL_CPU.json')]:
  q=ROOT/'reports/reused'/dest;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(src.read_bytes())
 # Replace frozen qualification's special-case resource-only predicate with
 # a hash-bound control certificate that enumerates every actual changed file.
 p=ROOT/'performance_legacy.py';s=p.read_text(encoding='utf-8');tree=ast.parse(s);node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='qualification_binding')
 code='''def qualification_binding(folder):
 actual=sources();manifest={row['path']:{'bytes':row['bytes'],'sha256':row['sha256']} for row in read(Path(folder)/'manifest.json')}
 required={name:value for name,value in actual.items() if name in EXECUTION_ROOTS or name in EXTRAS or name.startswith(('baseline/','candidate/','tests/'))}
 changed=sorted(name for name,value in required.items() if manifest.get(name)!=value)
 from control_binding import verify
 proof=verify(ROOT)
 if changed!=sorted(proof['qualified_execution_deltas']):raise ValueError('Unexpected qualification execution/input drift: '+str(changed))
 for name in changed:
  if manifest[name]['sha256']!=proof['original_qualified_execution_sha256'][name] or required[name]['sha256']!=proof['accepted_control_source_sha256'][name]:raise ValueError('Exact original/new control binding differs')
 return {'exact_execution_and_input_files':len(required)-len(changed),'changed_control_files':changed,'manifest_sha256':sha(Path(folder)/'manifest.json'),'control_only_source_delta':{'certificate_sha256':sha(ROOT/proof['certificate_file']),'all_numerical_native_PPO_functions_unchanged':True,'actual_CPU_full_size_tail_accepted':True},'observation_and_reporting_helpers_do_not_execute_in_the_qualified_worker':False}
'''
 lines=s.splitlines(keepends=True);lines[node.lineno-1:node.end_lineno]=[code];p.write_text(''.join(lines),encoding='utf-8')
 for p in ROOT.rglob('*.py'):
  if not any(x in p.relative_to(ROOT).parts for x in ('reports','__pycache__')):ast.parse(p.read_bytes())
 write('reports/DIRECT_FORWARD_ACTIVATION.json',{'status':'DIRECT_USER_AUTHORITY_REGISTERED_CPU_SOURCE_CAPACITY_GATES_PENDING','authority_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'approved_draft_sha256':required['approved_draft_sha256'],'source_reply':direct,'global_policy_state_and_Goal_modified':False,'old_files_unchanged':True,'new_scientific_training':False})
 write('reports/preparation-bootstrap.json',{'aggregation_id':'framework-v10-bootstrap','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':'NEW_SCOPE_REGISTERED_NOT_YET_FROZEN','revision':ROOT.name,'CPU_gates_required':True,'GPU_registered':0}))
if __name__=='__main__':main()
