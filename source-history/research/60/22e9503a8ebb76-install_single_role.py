"""Install exact single-role adapters; complete worker/math remains untouched."""
import ast,datetime,json,pathlib,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
OLD=ROOT.parent/'v12_20261108_reviewed_B4_after_exit_repair'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def main():
 began=time.monotonic();scope=read(ROOT/'LIFECYCLE_SCOPE.json')
 # Keep the real launcher in the established run_job entry. Metadata sealing
 # extracts its authenticated bootstrap from that exact entry's AST.
 (ROOT/'run_job.py').write_bytes((ROOT/'single_run_job.py').read_bytes())
 proposal=read(OLD/'GPU_SHARED_PROPOSAL.json');proposal.update(scope=scope['scope'],status='RESOURCE_CONDITIONS_ONLY_NOT_EXECUTION_AUTHORITY',timed_new_order=['B-candidate-full-lifecycle'],new_GPU_seconds_max=10200,new_complete_measurements_requested=0,historical_A_reused_all_four=True,new_round_CPU_seconds_max=7200,project_CPU_hours_max=77,whole_case_seconds=10200,runtime_seconds=9960,activation_boundary='Only a new SINGLE_LIFECYCLE_AUTHORITY primary human receipt authorizes the one full-worker lifecycle. Old scopes and delegated reports cannot mint a GPU ticket.')
 (ROOT/'GPU_SHARED_PROPOSAL.json').write_text(json.dumps(proposal,indent=2),encoding='utf-8')
 scope_source=(ROOT/'lifecycle_scope.py').read_text(encoding='utf-8');tree=ast.parse(scope_source)
 functions='\n\n'.join(ast.unparse(next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)) for name in ['validate_authority','validate_role'])
 header='''"""One exact full-lifecycle ticket; immutable packet and original guards."""
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,time,signal,re
signal.alarm(10230);connected_at=time.time()
P=json.loads(sys.stdin.readline(16*2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
'''+functions+'''
def bound_json(name):
 rows=[r for r in P['files'] if r['path']==name]
 if len(rows)!=1:raise ValueError('Exactly one bound scope source required')
 row=rows[0];data=base64.b64decode(row['data'],validate=True)
 if len(data)>512*1024 or len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Scope source bytes differ')
 return json.loads(data),row['sha256']
scope,scope_sha=bound_json('LIFECYCLE_SCOPE.json')
if scope!='''+repr(scope)+''':raise ValueError('Exact new one-case scope differs')
authority,_=bound_json('SINGLE_LIFECYCLE_AUTHORITY.json');validate_authority(authority,scope_sha,scope['plan_sha256'])
if P.get('benchmark_case') is not None or P.get('control_preaccept') or P.get('qualification'):raise ValueError('No benchmark, preview or old qualification role')
validate_role(P['kind'],P['worker'],P['arguments'],P['maximum_seconds'],P['CPU_cores'],P['interactive_archive'],P.get('lifecycle_single',False),P.get('archive_reuse',False))
if not re.fullmatch(r'framework-v13-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',P['case']) or P['suffix']!=P['case'][-10:]:raise ValueError('New owned namespace differs')
scope_exception=None
if P['kind']=='GPU':
 if P['end_to_end_deadline_unix']!=P['case_started_unix']+10200:raise ValueError('Fixed whole10200s differs')
 protocol,protocol_sha=bound_json('SINGLE_LIFECYCLE_PROTOCOL.json')
 if protocol_sha!=P['protocol_sha256'] or protocol['status']!='FROZEN_BEFORE_SINGLE_FULL_LIFECYCLE':raise ValueError('Frozen single protocol hash differs')
 manifest={r['path']:{'bytes':r['bytes'],'sha256':r['sha256']} for r in P['files'] if r['path']!='SINGLE_LIFECYCLE_PROTOCOL.json'}
 if manifest!=protocol['source_files']:raise ValueError('Frozen complete source set differs')
 signal.alarm(max(1,int(P['end_to_end_deadline_unix']-time.time())))
else:
 if P['CPU_whole_deadline_unix']!=P['CPU_whole_started_unix']+1800:raise ValueError('CPU whole1800s differs')
 P['maximum_seconds']=min(P['maximum_seconds'],int(P['CPU_whole_deadline_unix']-time.time()-30))
 if P['maximum_seconds']<60:raise TimeoutError('Insufficient original CPU time after actual delivery')
 signal.alarm(max(1,int(P['CPU_whole_deadline_unix']-time.time())))
'''
 old=(ROOT/'remote_job.py').read_text(encoding='utf-8');tail=old[old.index('if root.is_symlink()'):]
 # No legacy benchmark can be reached: it was explicitly rejected above.
 tail=tail.replace("if (P.get('benchmark_case') is not None or P.get('control_preaccept')) and time.time()-P['case_started_unix']>210", "if P.get('lifecycle_single') and time.time()-P['case_started_unix']>210")
 tail=tail.replace("if P.get('control_preaccept'):ticket['control_preaccept']=True", "if P.get('lifecycle_single'):ticket.update(lifecycle_single=True,protocol_sha256=P['protocol_sha256'],scope_sha256=scope_sha,case_started_unix=P['case_started_unix'],end_to_end_deadline_unix=P['end_to_end_deadline_unix'])")
 tail=tail.replace("if gpu is None:raise RuntimeError('No GPU4 share satisfies authorized memory reserve')", "if gpu is None:raise RuntimeError('No GPU4 share satisfies authorized memory reserve')")
 # Original unconditional index4 selection is supplemented with fixed UUID.
 marker="if P['kind']=='CPU' and not (P['CPU_cores']==1"
 assert marker in tail;tail=tail.replace(marker,"if P['kind']=='GPU' and gpu[1]!=scope['GPU']['uuid']:raise ValueError('Fixed GPU4 UUID differs')\n"+marker)
 remote=header+tail;ast.parse(remote);(ROOT/'remote_job.py').write_text(remote,encoding='utf-8')
 p=ROOT/'shared_gpu_policy.py';s=p.read_text(encoding='utf-8');t=ast.parse(s)
 node=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='require_authorization');lines=s.splitlines(keepends=True)
 replacement="def require_authorization(root):\n    root=Path(root)\n    from lifecycle_scope import authority\n    authority(root)\n    return json.loads((root/'GPU_SHARED_PROPOSAL.json').read_text(encoding='utf-8'))\n"
 lines[node.lineno-1:node.end_lineno]=[replacement];s=''.join(lines);ast.parse(s);p.write_text(s,encoding='utf-8')
 p=ROOT/'runtime.py';s=p.read_text(encoding='utf-8');marker=" if TICKET.get('benchmark_case') is not None:"
 assert marker in s;s=s.replace(marker," if TICKET.get('lifecycle_single'):\n  expected=json.loads((ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json').read_text())['environment']\n  if environment()!=expected:raise ValueError('Frozen full lifecycle environment drift')\n"+marker);ast.parse(s);p.write_text(s,encoding='utf-8')
 (ROOT/'reports/preparation-single-role-install.json').write_text(json.dumps({'aggregation_id':'framework-v13-single-role-install','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},indent=2),encoding='utf-8')
 print('SINGLE_ROLE_INSTALLED_NO_AUTHORITY_NO_GPU')
if __name__=='__main__':main()
