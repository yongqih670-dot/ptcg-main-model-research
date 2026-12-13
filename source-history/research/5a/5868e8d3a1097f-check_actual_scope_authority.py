"""Pure preflight checks bound to the actual direct-user forward decision."""
import ast,base64,copy,datetime,hashlib,importlib.util,json,time,types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];DRAFT=ROOT/'reports/forward-ticket-draft';started=time.monotonic()
spec=importlib.util.spec_from_file_location('approved_scope_pure_checks',DRAFT/'ticket_scope.py');scope=importlib.util.module_from_spec(spec);spec.loader.exec_module(scope)
actual=scope.bounds(7200,ROOT)
assert actual['whole_seconds']==8100 and actual['runtime_seconds']==7860
assert json.loads((ROOT/scope.AUTHORITY_FILE).read_text(encoding='utf-8'))['direct_user_reply']=='允许本轮八案前向使用135分钟'
def row(name):
    data=(ROOT/name).read_bytes()
    return {'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()}
tree=ast.parse((DRAFT/'remote_job.py').read_bytes());nodes=[];take=False
for node in tree.body:
    if isinstance(node,ast.FunctionDef) and node.name=='validate_authority':nodes.append(node)
    if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='scope_exception' for target in node.targets):take=True
    if take:
        if isinstance(node,ast.If) and 'wire_fixture_no_cache' in ast.unparse(node.test):break
        nodes.append(node)
class RemoveOnlyAlarm(ast.NodeTransformer):
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=='signal.alarm':return ast.Pass()
        return self.generic_visit(node)
code=compile(ast.fix_missing_locations(RemoveOnlyAlarm().visit(ast.Module(body=nodes,type_ignores=[]))),'<actual-approved-remote-preflight-only>','exec')
packet={'benchmark_case':0,'files':[row('AUTHORITY.json'),row(scope.AUTHORITY_FILE)],'scope_exception':actual['authority'],'kind':'GPU','CPU_cores':4,'maximum_seconds':7860,'case_started_unix':1000,'end_to_end_deadline_unix':9100}
def validate(value):
    env={'P':value,'base64':base64,'json':json,'hashlib':hashlib,'time':time};exec(code,env);return env['whole_limit']
checks=[]
for index in range(8):assert validate({**copy.deepcopy(packet),'benchmark_case':index})==8100;checks.append('Actual authority accepts eligible index'+str(index)+' structurally only')
old={**copy.deepcopy(packet),'files':[row('AUTHORITY.json')],'scope_exception':None,'maximum_seconds':6960,'end_to_end_deadline_unix':8200}
assert validate(old)==7200;checks.append('Without scope authority original120-minute boundary remains')
for label,changes in [('ninth index',{'benchmark_case':8}),('boolean index',{'benchmark_case':True}),('CPU job',{'kind':'CPU'}),('other CPU shares',{'CPU_cores':2}),('over135minutes',{'maximum_seconds':7861,'end_to_end_deadline_unix':9101}),('authority omitted',{'files':[row('AUTHORITY.json')],'scope_exception':None})]:
    try:validate({**copy.deepcopy(packet),**changes})
    except ValueError:checks.append('Reject '+label)
    else:raise AssertionError(label)
local_tree=ast.parse((DRAFT/'run_job.py').read_bytes());function=next(n for n in local_tree.body if isinstance(n,ast.FunctionDef) and n.name=='main');assignment=next(n for n in function.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='maximum' for t in n.targets));bound=compile(ast.Expression(assignment.value),'<actual-local-maximum-expression>','eval')
for kind,index,expected in [('CPU',None,1800),('CPU',0,1800),('GPU',None,5400),('GPU',0,7860)]:
    assert eval(bound,{'a':types.SimpleNamespace(kind=kind,benchmark_case=index)})==expected;checks.append('Original/nonbenchmark bound retained: '+kind+'/'+str(index)+'='+str(expected))
result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'checks':checks,'actual_authority_sha256':row(scope.AUTHORITY_FILE)['sha256'],'exact_draft_files_sha256':{name:hashlib.sha256((DRAFT/name).read_bytes()).hexdigest() for name in ('ticket_scope.py','remote_job.py','run_job.py','performance.py')},'only_pure_AST_preflight_executed':True,'server_GPU_jobs_or_registrations_started':0,'actual_test_seconds':time.monotonic()-started}
with (ROOT/'reports/ACTUAL_APPROVED_SCOPE_PREFLIGHT_CHECKS.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
print(json.dumps(result))
