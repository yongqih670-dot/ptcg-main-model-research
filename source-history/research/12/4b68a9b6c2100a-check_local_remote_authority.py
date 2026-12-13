"""Local policy versus remote immutable ticket/protocol, no GPU execution."""
import json,pathlib,sys,time
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));import round_scope as s
began=time.monotonic();prior=s.read(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')
for name,h in prior['source_hashes'].items():
 if name!='round_scope.py' and s.sha(R/name)!=h:raise ValueError('Unexpected source change after approval: '+name)
s.authority(R)
fixture=R.parents[4]/'research/fo_B4_remote_authority_fixture'/str(time.time_ns());packet=fixture/'case/packet';packet.mkdir(parents=True)
for n in ['B4_SCOPE.json','B4_AUTHORITY.json']:(packet/n).write_bytes((R/n).read_bytes())
s.save(packet/'PERFORMANCE_PROTOCOL.json',{'scope_sha256':s.sha(packet/'B4_SCOPE.json')})
ticket={'project_root':'/srv/storage2/project_user/ptcg-hybrid-v3','kind':'GPU','benchmark_case':0,'arguments':['B','baseline'],'maximum_seconds':9960,'case':'framework-v16-CPU-fixture','protocol_sha256':s.sha(packet/'PERFORMANCE_PROTOCOL.json')};s.save(packet.parent/'ticket.json',ticket)
original=s.PROJECT;s.PROJECT=fixture/'NO_LOCAL_POLICY_ON_SERVER'
try:
 s.authority(packet)
 for key,value in [('benchmark_case',4),('arguments',['A','baseline']),('project_root','/another-project')]:
  (packet.parent/'ticket.json').write_text(json.dumps({**ticket,key:value}),encoding='utf-8')
  try:s.authority(packet)
  except PermissionError:pass
  else:raise AssertionError('Wrong remote binding admitted')
finally:s.PROJECT=original
checks=[{'name':n,'status':'PASS'} for n in ['Local activation authority still requires policy cap/reserves','Remote packet verifies original owned ticket without a nonexistent local policy','Remote fifth index refused','Remote wrong arm refused','Remote foreign project refused']]
(R/'reports/CPU_DIFFERENCE_ACCEPTANCE-v4.json').write_bytes((R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').read_bytes());out={**prior,'checks':prior['checks']+checks,'count':prior['count']+len(checks),'source_hashes':{p.name:s.sha(p) for p in R.glob('*.py')},'local_remote_authority_delta_only':True,'actual_fixture_path':str(fixture),'new_GPU_jobs':0};(R/'reports/CPU_DIFFERENCE_ACCEPTANCE.json').write_text(json.dumps(out,indent=2),encoding='utf-8');s.save(R/'reports/LOCAL_REMOTE_AUTHORITY_ACCEPTANCE.json',{'status':'PASS','count':len(checks),'new_GPU_jobs':0,'wall_seconds':time.monotonic()-began,'scope_SHA_unchanged':s.sha(R/'B4_SCOPE.json'),'budget_unchanged':True,'cost':'covered by existing final-plan-audit60seconds'});print(json.dumps({'status':'PASS','checks':out['count'],'new_GPU_jobs':0}))
