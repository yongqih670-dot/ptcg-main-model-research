"""Namespace and role deltas only; original full computation worker exact."""
import ast,json,pathlib
R=pathlib.Path(__file__).resolve().parents[1];old=R.parent/'v13_20261108_full_B_lifecycle'
text=(old/'run_job.py').read_text()
text=text.replace('from lifecycle_scope import ROOT,read,sha,sources,authority,validate_role,admit_single,latch','from round_scope import ROOT,read,sha,sources,authority,validate_role,protocol_check,admit_case,latch')
text=text.replace("p.add_argument('--lifecycle-single',action='store_true')","p.add_argument('--b4-case',type=int,required=True)")
text=text.replace('a.lifecycle_single,a.archive_case is not None','a.b4_case')
text=text.replace("authority(ROOT);protocol=admit_single(ROOT) if a.kind=='GPU' else None","authority(ROOT);protocol=protocol_check()")
start=text.index(' from accounting import availability,pending,parent_hours');end=text.index(" suffix=uuid.uuid4()",start)
text=text[:start]+" from accounting import available\n if available()['GPU']<10200:raise RuntimeError('GPU case cannot fit unchanged ordinary/final budgets')\n"+text[end:]
text=text.replace("framework-v13-","framework-v16-").replace('PTCG_V13_','PTCG_V16_')
start=text.index("  if a.kind=='GPU':\n   with (ROOT/'reports/SINGLE_REGISTRATION.json')");end=text.index('  logical=0',start)
text=text[:start]+"  admit_case(a.b4_case,a.arguments[1],case)\n"+text[end:]
text=text.replace("SINGLE_LIFECYCLE_PROTOCOL.json","PERFORMANCE_PROTOCOL.json").replace("lifecycle_single=True,","benchmark_case=a.b4_case,")
text=text.replace("'authority':'Single full B lifecycle only; new primary authority is separately hash-bound; no science or B4.'","'authority':'One new B4 only, primary exact CPU authority separately hash-bound; no science or replacement round.'")
text=text.replace('from lifecycle_scope import validate_single_result\n   validate_single_result(raw)',"from performance_legacy import validate_complete\n   validate_complete(raw,'B',a.arguments[1])")
text=text.replace("'performance_sample':False","'performance_sample':True")
text=text.replace("'One full lifecycle failed; no retry, no replacement and no automatic B4'","'GPU wrapper anomaly; block later GPU pending frozen evidence classification; no retry or replacement'")
ast.parse(text);(R/'run_job.py').write_text(text,encoding='utf-8')
# Same decoder/bounded relay/owner/mount/cgroup/GPU/normal-terminal path.
oldtext=(old/'remote_job.py').read_text();bound=oldtext[oldtext.index('def bound_json('):oldtext.index("scope,scope_sha=bound_json(")]
tree=ast.parse((R/'round_scope.py').read_text());functions='\n'.join(ast.unparse(n) for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ['validate_scope','validate_authority','validate_role'])
header=oldtext[:oldtext.index('def validate_authority(')]+'ORDER='+repr(['baseline','candidate','candidate','baseline'])+'\nPLAN_SHA='+repr('349d566d86c5133e6a607e6375dd75f247b24f5bc231184a38b09c9033965ca3')+'\n'+functions+'\n'+bound
checks='''scope,scope_sha=bound_json('B4_SCOPE.json');validate_scope(scope)
authority,_=bound_json('B4_AUTHORITY.json');validate_authority(authority,scope_sha,scope)
validate_role(P['kind'],P['worker'],P['arguments'],P['maximum_seconds'],P['CPU_cores'],P['interactive_archive'],P.get('benchmark_case'))
if P.get('lifecycle_single') or P.get('qualification') or P.get('control_preaccept') or P.get('archive_reuse'):raise ValueError('No old role, CPU worker, qualification or extra trial')
if not re.fullmatch(r'framework-v16-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}',P['case']) or P['suffix']!=P['case'][-10:]:raise ValueError('Exact new owned namespace required')
if P['end_to_end_deadline_unix']!=P['case_started_unix']+10200:raise ValueError('Unchanged whole GPU10200s')
protocol,protocol_sha=bound_json('PERFORMANCE_PROTOCOL.json')
if protocol_sha!=P['protocol_sha256'] or protocol['status']!='FROZEN_BEFORE_MEASUREMENT' or protocol['scope_sha256']!=scope_sha:raise ValueError('Exact frozen B4 protocol required')
manifest={r['path']:{'bytes':r['bytes'],'sha256':r['sha256']} for r in P['files'] if r['path']!='PERFORMANCE_PROTOCOL.json'}
if manifest!=protocol['source_files']:raise ValueError('Frozen complete source set differs')
signal.alarm(max(1,int(P['end_to_end_deadline_unix']-time.time())))
scope_exception=None
'''
tail=oldtext[oldtext.index('if root.is_symlink()'):]
tail=tail.replace("if P['kind']=='GPU' and gpu[1]!=scope['GPU']['uuid']", "if P['kind']=='GPU' and gpu[1]!='GPU-00000000-0000-0000-0000-12b9377cbe7e'")
tail=tail.replace("if P.get('lifecycle_single') and time.time()-P['case_started_unix']>210", "if P.get('benchmark_case') is not None and time.time()-P['case_started_unix']>210")
tail=tail.replace('ptcg-framework-v13-','ptcg-framework-v16-')
text=header+checks+tail;ast.parse(text);(R/'remote_job.py').write_text(text,encoding='utf-8')
for name in ['fenced_terminal_support.py','ssh_preinitialize.py','shared_preflight.py']:
 text=(R/name).read_text().replace('framework-v13-','framework-v16-').replace('PTCG_V13_','PTCG_V16_');ast.parse(text);(R/name).write_text(text,encoding='utf-8')
p=R/'shared_gpu_policy.py';text=p.read_text().replace('from lifecycle_scope import authority','from round_scope import authority');p.write_text(text,encoding='utf-8')
print(json.dumps({'status':'NEW_ROLE_INSTALLED_NOT_AUTHORIZED','worker_byte_exact':(R/'full_worker.py').read_bytes()==(old/'full_worker.py').read_bytes(),'GPU_launches':0}))
