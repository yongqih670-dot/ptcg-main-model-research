"""Preserve the rejection; restore a direct-primary-approval gate, no retry."""
import ast,datetime,json,pathlib,sys,time,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,x):
 with (ROOT/n).open('x',encoding='utf-8') as f:json.dump(x,f,indent=2,ensure_ascii=False)
def main():
 began=time.monotonic();assert not (ROOT/'reports/SINGLE_EXECUTION_START.json').exists() and not (ROOT/'reports/SINGLE_REGISTRATION.json').exists() and not (PROJECT/'research/autonomy/job.lock').exists()
 error='该命令会启动一次最长170分钟的真实GPU生命周期并写入远端作业；当前可信用户消息仅要求分析任务情况，缺少对这次新单案执行的明确授权，且既有止损边界禁止自动追加测量。'
 put('reports/AUTO_REVIEW_REJECTION.json',{'status':'REJECTED_BEFORE_PROCESS_CREATION_NO_GPU_JOB','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'action':'execute_one_full_lifecycle.py managed foreground one full B/candidate GPU lifecycle','reason_verbatim':error,'do_not_bypass':True,'attempt_was_registered':False,'new_GPU_seconds':0,'all_independent_CPU_work_retained':True,'required_next':'Explicit primary human confirmation for this already prepared single-case action; no alternate entry or automatic retry','science_credit':0})
 p=ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json';archived=ROOT/'reports/REJECTED_APP_DELEGATION_AUTHORITY.json'
 assert p.resolve().parent==ROOT.resolve() and archived.resolve().parent==ROOT.resolve()/'reports'
 prior=read(p);p.rename(archived)
 p=ROOT/'lifecycle_scope.py';s=p.read_text(encoding='utf-8')
 put('reports/AUTHORITY_SOURCE_BEFORE_AUTO_REVIEW_HOLD.json',{'source':s,'sha256':sha(p)})
 s=s.replace("'status':'AUTHORIZED_SINGLE_ENGINEERING_LIFECYCLE'","'status':'CONFIRMED_BY_PRIMARY_HUMAN'").replace("'source_kind':'existing_primary_engineering_scope_plus_user_requested_app_delegation'","'source_kind':'primary_user_message_or_reply'")
 s=s.replace("value.get('reported_user_text')","value.get('direct_user_text')").replace("value['reported_user_text']","value['direct_user_text']")
 s=s.replace('Exact bounded single-case engineering authority and recorded user-requested app delegation required','Exact new single-case primary human authority required').replace('Reported user text and actual app handoff source event are required','Original primary human text and source event are required').replace('Single lifecycle has no recorded bounded engineering authority','Single lifecycle has no direct primary human approval after auto-review rejection')
 ast.parse(s);p.write_text(s,encoding='utf-8')
 function=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority')
 p=ROOT/'remote_job.py';t=p.read_text(encoding='utf-8');node=next(n for n in ast.parse(t).body if isinstance(n,ast.FunctionDef) and n.name=='validate_authority');lines=t.splitlines(keepends=True);lines[node.lineno-1:node.end_lineno]=[ast.unparse(function)+'\n'];p.write_text(''.join(lines),encoding='utf-8')
 draft={k:v for k,v in prior.items() if k not in ['reported_user_text','source_event','recorded_at','authority_interpretation_sha256','independent_ephemeral_human_readback_available']};draft.update(status='DRAFT_REQUIRES_DIRECT_PRIMARY_APPROVAL',source_kind='primary_user_message_or_reply',direct_user_text='',source_event='',auto_review_rejection_sha256=sha(ROOT/'reports/AUTO_REVIEW_REJECTION.json'),no_GPU_execution_authority=True)
 put('SINGLE_LIFECYCLE_AUTHORITY_DRAFT.json',draft)
 previous=read(ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json');put('reports/FULL_PATH_CPU_ACCEPTANCE_BEFORE_AUTO_REVIEW_HOLD.json',previous)
 previous['source_hashes'].update({'lifecycle_scope.py':sha(ROOT/'lifecycle_scope.py'),'remote_job.py':sha(ROOT/'remote_job.py')});previous['primary_human_authority_still_required']=True;previous['auto_review_rejection_sha256']=sha(ROOT/'reports/AUTO_REVIEW_REJECTION.json');previous['gates']['auto_review_rejection_preserved_and_actual_authority_path_removed']=True
 (ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json').write_text(json.dumps(previous,indent=2),encoding='utf-8')
 # No invocation of the rejected executable: inspect/validate only.
 sys.path.insert(0,str(ROOT));from lifecycle_scope import authority
 try:authority(ROOT)
 except PermissionError:pass
 else:raise AssertionError('Missing actual primary approval did not block authority')
 from single_accounting import scope_availability
 assert scope_availability()['GPU']==0
 put('reports/preparation-auto-review-hold.json',{'aggregation_id':'framework-v13-auto-review-hold','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 print('AUTO_REVIEW_REJECTION_PRESERVED_ACTUAL_GPU_AUTHORITY_REMOVED_NO_RETRY')
if __name__=='__main__':main()
