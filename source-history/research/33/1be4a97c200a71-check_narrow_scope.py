"""Pure local validation of the unactivated proposal; never issues a ticket."""
import ast,base64,copy,datetime,hashlib,importlib.util,json,time
from pathlib import Path

DRAFT=Path(__file__).resolve().parent
ROOT=DRAFT.parents[1]
started=time.monotonic()
checks=[]

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

spec=importlib.util.spec_from_file_location('unactivated_ticket_scope',DRAFT/'ticket_scope.py')
scope=importlib.util.module_from_spec(spec);spec.loader.exec_module(scope)
tree=ast.parse((DRAFT/'ticket_scope.py').read_text())
function=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='validate_authority')
required=eval(compile(ast.Expression(function.body[0].value),'<draft-required-fields>','eval'),{'__builtins__':{},'list':list,'range':range})
parent=digest(ROOT/'AUTHORITY.json')
fixture={**required,'parent_authority_sha256':parent,'direct_user_reply':'SYNTHETIC UNIT FIXTURE ONLY; NO USER APPROVAL'}
assert not (ROOT/scope.AUTHORITY_FILE).exists()
assert scope.bounds(7200,ROOT)=={'whole_seconds':7200,'runtime_seconds':6960,'authority':None}
checks.append('Actual ROOT without approval retains original7200/6960; no authority file created')
assert scope.validate_authority(fixture,parent)==8100
checks.append('Pure synthetic exact revision/A/B scope accepted structurally only')

for key,value in [('status','PENDING'),('scope','another-stage'),('revision','v5'),('qualified_cases',{'A':'foreign','B':required['qualified_cases']['B']}),('project_id','foreign'),('new_whole_job_seconds',8200),('runtime_seconds',8000),('allowed_indices',list(range(9))),('scientific_credit',1),('old_tickets_unchanged',False),('parent_authority_sha256','0'*64),('direct_user_reply','')]:
    altered=copy.deepcopy(fixture);altered[key]=value
    try:scope.validate_authority(altered,parent)
    except ValueError:checks.append('Local scope rejects changed '+key)
    else:raise AssertionError(key)

remote=ast.parse((DRAFT/'remote_job.py').read_text())
remote_function=next(x for x in remote.body if isinstance(x,ast.FunctionDef) and x.name=='validate_authority')
assert ast.dump(function,include_attributes=False)==ast.dump(remote_function,include_attributes=False)
checks.append('Local and actual remote authority validators are exact same AST')
selected=[];take=False
for node in remote.body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='scope_exception' for t in node.targets):take=True
    if take:
        if isinstance(node,ast.If) and 'wire_fixture_no_cache' in ast.unparse(node.test):break
        selected.append(copy.deepcopy(node))
class WithoutAlarm(ast.NodeTransformer):
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=='signal.alarm':return ast.Pass()
        return self.generic_visit(node)
program=ast.fix_missing_locations(WithoutAlarm().visit(ast.Module(body=selected,type_ignores=[])))
code=compile(program,'<exact-draft-remote-preflight-with-only-alarm-removed>','exec')

def row(name,data):return {'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()}
parent_row=row('AUTHORITY.json',(ROOT/'AUTHORITY.json').read_bytes())
authority=row(scope.AUTHORITY_FILE,json.dumps(fixture,sort_keys=True).encode())
exception={'path':scope.AUTHORITY_FILE,'sha256':authority['sha256'],'whole_seconds':8100,'runtime_seconds':7860,'allowed_indices':list(range(8))}
packet={'benchmark_case':0,'files':[parent_row,authority],'scope_exception':exception,'kind':'GPU','CPU_cores':4,'maximum_seconds':7860,'case_started_unix':1000,'end_to_end_deadline_unix':9100}

def preflight(value):
    env={'P':value,'base64':base64,'json':json,'hashlib':hashlib,'validate_authority':scope.validate_authority,'time':time}
    exec(code,env)
    return env['whole_limit']

assert preflight(copy.deepcopy(packet))==8100
checks.append('Actual remote preflight accepts synthetic135min structure; no filesystem/network/job execution')
old={**copy.deepcopy(packet),'files':[parent_row],'scope_exception':None,'maximum_seconds':6960,'end_to_end_deadline_unix':8200}
assert preflight(old)==7200
checks.append('Actual remote preflight retains original120min without authority')
variations=[('absent authority',{'files':[parent_row],'scope_exception':None}),('CPU kind',{'kind':'CPU'}),('changed CPU shares',{'CPU_cores':2}),('ninth index',{'benchmark_case':8}),('negative index',{'benchmark_case':-1}),('boolean index',{'benchmark_case':True}),('longer runtime',{'maximum_seconds':7861,'end_to_end_deadline_unix':9101}),('longer whole deadline',{'end_to_end_deadline_unix':9101}),('foreign scope hash',{'scope_exception':{**exception,'sha256':'0'*64}})]
for label,changes in variations:
    modified={**copy.deepcopy(packet),**changes}
    try:preflight(modified)
    except ValueError:checks.append('Actual remote preflight rejects '+label)
    else:raise AssertionError(label)
assert not (ROOT/scope.AUTHORITY_FILE).exists()
assert not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
result={'status':'PASS','checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'tests':checks,'draft_only_not_activated':True,'actual_user_approval_still_pending':True,'synthetic_fixture_is_not_authorization':True,'no_server_or_job_started':True,'source_sha256':{p.name:digest(p) for p in [DRAFT/'ticket_scope.py',DRAFT/'remote_job.py',Path(__file__)]},'actual_wall_seconds':time.monotonic()-started}
with (DRAFT/'NARROW_SCOPE_CURRENT_CHECKS.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
print(json.dumps(result))
