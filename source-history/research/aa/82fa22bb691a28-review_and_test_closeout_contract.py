"""Offline lifecycle-contract repair proposal; never changes the used packet."""
import ast,contextlib,datetime,hashlib,io,json,pathlib,sys,time,types
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from performance import read,sha,save_new
def main():
 began=time.monotonic();out=ROOT/'reports/inactive-closeout-contract-repair-3'
 if __import__('os').name=='nt':out=pathlib.Path('\\\\?\\'+str(out.resolve()))
 out.mkdir()
 original=(ROOT/'closeout_bundle.py').read_text(encoding='utf-8');tree=ast.parse(original)
 fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='archive_extras')
 original_names=ast.literal_eval(next(n.value for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='names' for t in n.targets)))
 # A partial-only cut owns no complete-update opponent publication; never
 # fabricate that publication/audit to satisfy the full-update contract.
 partial_names=[n for n in original_names if n not in ['TR17-selfplay-snapshot-audit.json','full-update.json']]+['partial-preaccept.json']
 candidate=original.replace('def archive_extras(work,backend,outbox,drain,keepalive=None):','def archive_extras(work,backend,outbox,drain,keepalive=None,required_names=None):')
 marker=" names=sorted(set(names)|"
 addition=" if required_names is not None:\n  if not r.TICKET.get('control_preaccept') or r.TICKET.get('kind')!='GPU':raise ValueError('Only explicit partial-only GPU preaccept may use its own phase contract')\n  if required_names!="+repr(partial_names)+":raise ValueError('Exact declared partial-preaccept artifacts required')\n  names=required_names\n for name in names:\n  if not (work/name).is_file():raise FileNotFoundError('Required closeout artifact missing: '+name)\n"
 assert marker in candidate;candidate=candidate.replace(marker,addition+marker)
 ast.parse(candidate);(out/'closeout_bundle.py').write_text(candidate,encoding='utf-8')
 preview=(ROOT/'control_preaccept_worker.py').read_text(encoding='utf-8')
 preview=preview.replace("atomic_json(work/'full-update.json',{'status':'NOT_A_COMPLETED_UPDATE','control_preaccept_only':True,'positive_engineering_steps':2,'science_credit':0})", "atomic_json(work/'partial-preaccept.json',{'status':'PARTIAL_ENGINEERING_STATE_PRESERVED','control_preaccept_only':True,'positive_engineering_steps':2,'completed_PPO_updates':0,'science_credit':0})")
 assert "extra=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive)" in preview
 preview=preview.replace("extra=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive)","extra=archive_extras(work,backend,outbox,drain,keepalive=archive_keepalive,required_names="+repr(partial_names)+")")
 ast.parse(preview);(out/'control_preaccept_worker.py').write_text(preview,encoding='utf-8')
 # Execute exact old/new closeout functions over actual local files and
 # actual hashes. Backend/ACK peers here are explicitly synthetic, not GPU,
 # remote recovery, numeric or original-byte archive acceptance evidence.
 r_stub=types.SimpleNamespace(guard=lambda *a:None,TICKET={'control_preaccept':True,'kind':'GPU'})
 def namespace(source):
  f=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='archive_extras')
  ns={'json':json,'os':__import__('os'),'Path':pathlib.Path,'r':r_stub};exec(compile(ast.Module(body=[f],type_ignores=[]),'EXPLICIT_SYNTHETIC_LOCAL_CLOSEOUT_FIXTURE','exec'),ns);return ns['archive_extras']
 old=namespace(original);new=namespace(candidate)
 class Objects:
  def __init__(self):self.reader=types.SimpleNamespace(open=lambda p:pathlib.Path(p).open('rb'));self.data={}
  def put(self,writer,size,kind):
   stream=io.BytesIO();writer(stream);data=stream.getvalue();assert len(data)==size
   h=hashlib.sha256(data).hexdigest();ref={'path':'objects/data-'+h+'.bin','bytes':size,'sha256':h};self.data[ref['path']]=data;return ref
 class Box:
  def __init__(self):self.rows=[]
  def queue(self,p,h):self.rows.append((p,h))
 def fixture(label,names):
  work=out/label;work.mkdir()
  for name in names:(work/name).write_bytes(b'EXPLICIT_SYNTHETIC_BYTES' if name.endswith('.pt') else b'{"synthetic":true}')
  return work,types.SimpleNamespace(objects=Objects()),Box()
 checks=[]
 work,b,box=fixture('original-partial-contract-negative',[n for n in original_names if n!='TR17-selfplay-snapshot-audit.json'])
 try:old(work,b,box,lambda *args:{'synthetic_ACK':True})
 except FileNotFoundError as e:assert 'TR17-selfplay-snapshot-audit.json' in str(e)
 else:raise AssertionError('Original missing artifact not reproduced')
 checks.append('Original full-update closeout actually raises on partial-path missing snapshot audit')
 work,b,box=fixture('new-partial-positive',partial_names)
 report=new(work,b,box,lambda *args:{'synthetic_ACK':True},required_names=partial_names)
 assert report['lossless_original_bytes'] and 'TR17-selfplay-snapshot-audit.json' not in report['files'] and 'full-update.json' not in report['files'] and 'partial-preaccept.json' in report['files']
 for n,ref in report['original_file_references'].items():assert b.objects.data[ref['path']]==(work/n).read_bytes()
 checks.append('Explicit partial-only contract preserves every actual fixture byte; no fabricated update or snapshot audit')
 for missing in partial_names:
  work,b,box=fixture('missing-'+missing.replace('.','-'),[n for n in partial_names if n!=missing])
  try:new(work,b,box,lambda *args:{'synthetic_ACK':True},required_names=partial_names)
  except FileNotFoundError:pass
  else:raise AssertionError('Required partial artifact omitted: '+missing)
  assert not box.rows and not b.objects.data
 checks.append('Every missing required artifact rejected before object creation or ACK mutation: '+str(len(partial_names)))
 work,b,box=fixture('full-update-unchanged',original_names)
 full=new(work,b,box,lambda *args:{'synthetic_ACK':True})
 assert set(original_names)<=set(full['files'])
 checks.append('Default complete-update path retains the full original mandatory artifact set')
 r_stub.TICKET={'kind':'CPU'};work,b,box=fixture('foreign-role-negative',partial_names)
 try:new(work,b,box,lambda *args:{'synthetic_ACK':True},required_names=partial_names)
 except ValueError:pass
 else:raise AssertionError('Wrong role accepted partial contract')
 checks.append('Foreign/CPU role cannot activate partial-only closeout')
 assert (ROOT/'reports/STOP_LOSS.json').exists()
 from execution_boundaries import admit_GPU
 for kind in [True,False]:
  try:admit_GPU(ROOT,kind)
  except RuntimeError as e:assert 'Stop-loss' in str(e)
  else:raise AssertionError('Actual stopped scope reopened')
 checks.append('Actual used scope remains GPU-blocked after offline proposal tests')
 proposal={'status':'CPU_CONTRACT_REPAIR_PROPOSAL_TESTED_NOT_ACTIVATED','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'synthetic_local_file_fixtures_only':True,'not_a_real_GPU_or_archive_ACK_acceptance':True,'used_packet_sources_unchanged':{'closeout_bundle.py':sha(ROOT/'closeout_bundle.py'),'control_preaccept_worker.py':sha(ROOT/'control_preaccept_worker.py')},'proposal_directory':str(out),'proposed_sources':{n:sha(out/n) for n in ['closeout_bundle.py','control_preaccept_worker.py']},'original_full_update_required_files':original_names,'partial_preaccept_required_files':partial_names,'missing_each_negative_cases':len(partial_names),'new_GPU_work':0,'automatic_retry_or_new_four_case_round':False,'real_GPU_full_lifecycle_still_unpassed':True,'science_credit':0,'wall_seconds':time.monotonic()-began}
 save_new(ROOT/'reports/INACTIVE_CLOSEOUT_CONTRACT_REPAIR_ACCEPTANCE.json',proposal)
 save_new(ROOT/'reports/preparation-inactive-closeout-contract-review.json',{'aggregation_id':'framework-v12-inactive-closeout-contract-review','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print(json.dumps({'status':proposal['status'],'checks':checks,'negative_cases':len(partial_names)}))
if __name__=='__main__':main()
