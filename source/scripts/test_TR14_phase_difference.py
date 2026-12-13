"""Execute real phase guards and compare unchanged accepted scientific calls."""
from pathlib import Path
import ast,base64,copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr14_scope import AUTH,TARGET,validate_remote
from ptcg_lab.tr14_prepare import validate_training
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
assert sha256(ROOT/AUTH['path'])==AUTH['sha256']
old=read_json(ROOT/'research/autonomy/TR13-training-frozen.json');new=dict(old,hypothesis_id='TR14',target_decisions=306957,decision_milestones=[306957])
validate_training(new,old)
bad=copy.deepcopy(new);bad['ppo']['actor_learning_rate']*=2
try:validate_training(bad,old)
except ValueError:pass
else:raise AssertionError('PPO alteration accepted')
scope={'authorization':AUTH,'absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
 'execution_limit_seconds':28800,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60}
assert validate_remote(scope,'derived_scientific','TR14')==28800
for key,value in [('absolute_unique_target',206935),('CPU_quota_cores',8),('execution_limit_seconds',28801)]:
 bad=dict(scope);bad[key]=value
 try:validate_remote(bad,'derived_scientific','TR14')
 except ValueError:pass
 else:raise AssertionError('Boundary widening accepted')
def calls(p):
 t=ast.parse(p.read_text(encoding='utf-8-sig'));names={'ppo_step','gae','collect_series','optimizer_for','load_full_actor'}
 return [ast.dump(n,include_attributes=False) for n in ast.walk(t) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in names]
assert calls(ROOT/'ptcg_lab/tr13_train.py')==calls(ROOT/'ptcg_lab/tr14_train.py')
# Run the actual server initialize authorization block without service/file mutations.
tree=ast.parse((ROOT/'ptcg_lab/server_trial_agent.py').read_text(encoding='utf-8-sig'))
initialize=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='initialize')
guard=next(n for n in initialize.body if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='authorized_TR13')
code=compile(ast.Module(body=[guard],type_ignores=[]),'actual_server_initialize_guard','exec')
for stage,target,authority in [('TR13',206935,{'path':'research/autonomy/authorizations/TR13-volume-100000-20261030.json','sha256':'66f917024fafd9771fce733878620c6a45c8d4b7abb6cb04435ac67ccc8fe601'}),('TR14',306957,AUTH)]:
 preview={'new_diagnostic_identity':stage,'engineering_only':False,'training_config':{'target_decisions':target},
  'TR13_runtime_scope':dict(scope,authorization=authority,absolute_unique_target=target)}
 def checked(value):
  raw=json.dumps(value).encode();p={'manifest_base64':base64.b64encode(raw).decode(),'manifest_sha256':hashlib.sha256(raw).hexdigest(),'mode':'derived_scientific'}
  exec(code,{'authorized_TR13':28800,'p':p,'base64':base64,'hashlib':hashlib,'json':json})
 checked(preview);bad=copy.deepcopy(preview);bad['training_config']['target_decisions']+=1
 try:checked(bad)
 except ValueError:pass
 else:raise AssertionError('Server accepted mismatched target')
for p in list((ROOT/'ptcg_lab').rglob('*.py'))+[ROOT/'scripts/execute_TR14.py']:
 ast.parse(p.read_text(encoding='utf-8-sig'))
atomic_json(D/'PHASE_DIFFERENCE_ACCEPTED.json',{'at':utcnow(),'complete':True,'scientific_PPO_GAE_collection_optimizer_actor_calls_unchanged':True,
 'inherited_scientific_settings_equal':True,'wrong_target_PPO_resource_or_time_rejected':True,
 'real_server_initialization_guard_accepts_exact_old_TR13_and_new_TR14_only':True,
 'source_immutable_TR13_driver':{'path':'ptcg_lab/tr13_train.py','sha256':sha256(ROOT/'ptcg_lab/tr13_train.py')},
 'latest_v28_CPU_and_inline_CUDA_restore_still_required':True})
print('PASS: exact new identity/target; original PPO/settings/calls; both server guards and unchanged hard boundaries')
