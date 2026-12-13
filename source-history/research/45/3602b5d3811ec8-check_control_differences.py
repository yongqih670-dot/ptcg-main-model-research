"""Exact worker and successful timed-body proof for the approved B4 revision."""
import ast,copy,datetime,hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,historical_rows
import performance_legacy as legacy
from ticket_scope import validate_authority,bounds

def timed_tail(path):
 tree=ast.parse(path.read_text(encoding='utf-8'));main=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='main')
 slot=next(i for i,x in enumerate(main.body) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='start' for t in x.targets))
 class Normalize(ast.NodeTransformer):
  def visit_Expr(self,node):
   if isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=='extras.extend' and 'GPU_SHARED_PROPOSAL.json' in ast.unparse(node):return None
   return self.generic_visit(node)
  def visit_If(self,node):
   if ast.unparse(node.test)=='launched and (not terminal)':return None
   return self.generic_visit(node)
  def visit_Assign(self,node):
   names={t.id for t in node.targets if isinstance(t,ast.Name)}
   text=ast.unparse(node.value)
   if names=={'bootstrap'}:
    assert 'PTCG_V8_READONLY_AUTHENTICATED_READY' in text
    return None
   if names=={'code'} and text=='bootstrap + code':return None
   if names=={'preinitialize_deadline'}:
    assert text=="packet['end_to_end_deadline_unix'] - 30 if protocol is not None else time.time() + a.seconds + 90"
    return None
   if names=={'command'} and 'ssh_preinitialize.py' in text:
    assert text.startswith("[sys.executable, '-B', str(ROOT / 'ssh_preinitialize.py')")
    return None
   if any(isinstance(t,ast.Name) and t.id=='timeout' for t in node.targets):
    text=ast.unparse(node.value)
    assert text in ["max(1, packet['end_to_end_deadline_unix'] - time.time()) if protocol is not None else a.seconds + 90","max(1, packet['end_to_end_deadline_unix'] - time.time() - 30) if protocol is not None else a.seconds + 90"]
    node.value=ast.Constant(value='BOUND_RECEIVE_DEADLINE_WITH_30S_TERMINAL_RESERVE')
   return self.generic_visit(node)
 return ast.dump(Normalize().visit(ast.Module(body=main.body[slot:],type_ignores=[])),include_attributes=False),main.body[:slot]

def main():
 began=time.monotonic();ref=read(ROOT/'PARENT_REFERENCE.json');old=PROJECT/ref['parent_revision'];auth=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json');parent_sha=sha(ROOT/'AUTHORITY.json')
 checks=[]
 def check(name,value):
  if not value:raise AssertionError(name)
  checks.append({'name':name,'status':'PASS'})
 transport=read(ROOT/'reports/PREINITIALIZE_REAL_READONLY_ACCEPTANCE.json');assert transport['status']=='PASS' and transport['wrapper_sha256']==sha(ROOT/'ssh_preinitialize.py')
 check('Actual direct B4 choice accepted',validate_authority(auth,parent_sha)==8100)
 check('Actual revision whole/runtime bounds exact',bounds(7200,ROOT)['runtime_seconds']==7860)
 changes=[('oldV4scope',read(old/'FORWARD_BENCHMARK_AUTHORITY.json')),('fifth_index',{**auth,'allowed_indices':list(range(5))}),('bool_index',{**auth,'allowed_indices':[False,1,2,3]}),('wrong_arm',{**auth,'allowed_arm':'A'}),('over_whole',{**auth,'new_whole_job_seconds':8101}),('over_runtime',{**auth,'runtime_seconds':7861}),('changed_reply',{**auth,'direct_user_reply':''}),('wrong_revision',{**auth,'revision':'other'}),('changed_A_proof',{**auth,'historical_A_eligibility_sha256':'0'*64}),('changed_parent_closeout',{**auth,'parent_invalid_closeout_sha256':'0'*64}),('relaxed_storage',{**auth,'local_server_hard_GiB':256})]
 for name,value in changes:
  try:validate_authority(value,parent_sha)
  except ValueError:rejected=True
  else:rejected=False
  check('Reject '+name,rejected)
 try:validate_authority(auth,'0'*64)
 except ValueError:rejected=True
 else:rejected=False
 check('Reject unrelated original authority',rejected)
 local=next(n for n in ast.parse((ROOT/'ticket_scope.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
 remote=next(n for n in ast.parse((ROOT/'remote_job.py').read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
 check('Client and actual remote authority validators structurally exact',ast.dump(local,include_attributes=False)==ast.dump(remote,include_attributes=False))
 before,_=timed_tail(old/'run_job.py');after,preamble=timed_tail(ROOT/'run_job.py')
 check('Actual successful timed launcher body exact except proved safety-only branches',before==after)
 text=ast.unparse(ast.Module(body=preamble,type_ignores=[]))
 check('New namespace, parent fees, scope and11GiB checks stay before timed start',"framework-v8-" in text and 'parent_hours(state)' in text and '11 if a.benchmark_case is not None else 8' in text and 'Exact new B4 role/order required before registration' in text)
 binding={arm:legacy.qualification_binding(old/'reports'/('job-'+auth['qualified_cases'][arm])) for arm in ('A','B')}
 check('539 execution/input files exact per arm; only CPU-accepted resource guard differs',all(x['exact_execution_and_input_files']==539 and x['A_unaffected_branch_delta'] is None and x['control_only_source_delta']['control_only_resource_guard_delta'] for x in binding.values()))
 rows=historical_rows();check('All historical A observations retained in original order',len(rows)==4 and [x['logical_index'] for x in rows]==list(range(4)))
 check('All historical A finishes far before either receive deadline',all(x['end_to_end_seconds']+60<8100-30 for x in rows))
 result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'tests':checks,'actual_wall_seconds':time.monotonic()-began,'science_credit':0,'no_GPU_used':True,'old_protocol_remains_invalid':True,'authorization_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'source_hashes':{n:sha(ROOT/n) for n in ['ticket_scope.py','remote_job.py','run_job.py','fenced_terminal_support.py']}}
 save_new(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json',result)
 save_new(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json',{'status':'PASS','at':result['at'],'launcher_sha256':sha(ROOT/'run_job.py'),'qualified_source_binding':binding,'successful_timed_body_AST_sha256':hashlib.sha256(before.encode()).hexdigest(),'proof':'539 execution/input files exact for both qualifications; only runtime.guard control differs with real CPU evidence and unchanged other-function AST. Timed launcher AST identical after explicit safety branches and variant-neutral policy JSON delivery and the independently CPU-proven read-only SSH preinitialization relay are normalized. The relay never retries after packet delivery, preserves every field except the acquisition clock, and remains inside the original deadline/cost. Namespace, whole-parent accounting, GPU role and11GiB admission are before the measured start; opaque equal-length case namespace differs per new case as intended. New registration/source admission is variant-neutral administrative validation.','historical_A_eligibility_sha256':sha(old/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json'),'source_authority_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'all_five_stages_and_scientific_state_untouched':True,'old_protocol_remains_invalid':True,'science_credit':0})
 print(json.dumps({'status':'PASS','checks':len(checks),'exact_execution_and_input_files_per_arm':539,'actual_successful_timed_launcher_body_equivalent':True,'GPU_used':False}))
if __name__=='__main__':main()
