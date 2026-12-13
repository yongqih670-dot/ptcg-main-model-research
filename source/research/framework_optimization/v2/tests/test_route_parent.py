"""Execute the generated real admission function with isolated evidence."""
import ast,copy,sys,types,unittest
from pathlib import Path
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1]

class RouteParentTests(unittest.TestCase):
    def setUp(self):
        source=(V2/'patches/route/ptcg_lab/shared_server_safety.py').read_text(encoding='utf-8')
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='validate_shared_server_job')
        self.handle={'unit':'ptcg-hybrid-trial-abcdef-7.service','invocation_id':'a'*32,'start_monotonic':'1234','host_boot_id':'same-host-boot'}
        self.props={'unit':self.handle['unit'],'InvocationID':'a'*32,'ExecMainStartTimestampMonotonic':'1234','LoadState':'loaded','ActiveState':'active','SubState':'exited','Result':'success','ExecMainStatus':'0','ControlGroup':''}
        self.values={'authority':{'allowed_gpu_indices':[4,5,6,7],'maximum_concurrent_gpus':1},
            'environment':{'complete':True,'remote_environment_installed_and_cpu_smoke_verified':True},
            'terminal':{'run_id':'parent','lease_epoch':7,'identity':self.handle,'host_boot_id':'same-host-boot','service_properties':self.props}}
        env={'__name__':'ptcg_lab.isolated_route_test','__package__':'ptcg_lab','REMOTE_KINDS':{'remote_training_check'},'_evidence':lambda root,spec:self.values[spec['name']]}
        exec(compile(ast.Module(body=[node],type_ignores=[]),'generated-admission','exec'),env);self.admit=env['validate_shared_server_job']
        self.config={'job_kind':'remote_training_check','workers':1,'engineering_only':True,'no_training_updates':True,'framework_v2_acceptance':{'kind':'checkpoint_difference'},
            'existing_restore_source':{'run_id':'parent','lease_epoch':7,'identity':self.handle},'parent_terminal_evidence':{'name':'terminal'}}
        self.state={'shared_server_safety':{'authorization':{'name':'authority'}}}
        self.scope=types.ModuleType('ptcg_lab.framework_v2_scope');self.scope.admit=lambda *a:{'actual_environment_evidence':{'name':'environment'}}
    def call(self):
        with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':self.scope}):return self.admit(Path('.'),self.config,self.state)
    def test_accepted_original_terminal_and_private_environment(self):self.call()
    def test_incomplete_environment_not_accepted(self):
        self.values['environment']['complete']=False
        with self.assertRaisesRegex(RuntimeError,'environment'):self.call()
    def test_wrong_parent_lease_and_active_child_rejected(self):
        self.values['terminal']['lease_epoch']=8
        with self.assertRaisesRegex(RuntimeError,'lease'):self.call()
        self.values['terminal']['lease_epoch']=7;self.props['ControlGroup']='/still-live'
        with self.assertRaisesRegex(RuntimeError,'terminal'):self.call()
    def test_nonzero_original_exit_rejected(self):
        self.props['ExecMainStatus']='1'
        with self.assertRaisesRegex(RuntimeError,'terminal'):self.call()
