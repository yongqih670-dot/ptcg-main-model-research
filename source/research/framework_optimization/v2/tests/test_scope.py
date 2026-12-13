from pathlib import Path
import ast,hashlib,importlib.util,json,sys,tempfile,types,unittest
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('framework_scope_test',V2/'source/framework_v2_scope.py');scope=importlib.util.module_from_spec(spec);spec.loader.exec_module(scope)


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/'candidate.py').write_text('fixed source',encoding='utf-8')
        digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        names=['scripts/run_experiment.py','ptcg_lab/server_trial.py','ptcg_lab/server_trial_agent.py','ptcg_lab/server_trial_worker.py','ptcg_lab/shared_server_safety.py','ptcg_lab/framework_v2_scope.py']
        targets={}
        for n in names:
            p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('fixture route',encoding='utf-8');targets[n]=digest(p)
        manifest={'source_files':{'candidate.py':digest(self.root/'candidate.py')},'integration_targets':targets}
        (self.root/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
        s={'engineering_only':True,'kind':'checkpoint_difference','write_read_MiB_per_second':4,'candidate_manifest_path':'manifest.json','candidate_manifest_sha256':digest(self.root/'manifest.json'),'full_parent_sha256':'exact-parent','full_parent_bytes':42}
        self.config={'job_kind':'remote_training_check','check_variant':'journal_io','framework_v2_acceptance':s,'existing_restore_source':{'checkpoint_reference':{'sha256':'exact-parent','bytes':42}}}
        receipt={'engineering_only':True,'TR12_resume':False,'new_scientific_training':False,'candidate_manifest_sha256':s['candidate_manifest_sha256'],
                 'workload_sha256':hashlib.sha256(json.dumps(s,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
        (self.root/'receipt.json').write_text(json.dumps(receipt),encoding='utf-8')
        self.state={'status':'stopped_by_user','current_user_pause':None,'engineering_scopes':{'framework_efficiency_v2':{'active':True,'receipt_path':'receipt.json','receipt_sha256':digest(self.root/'receipt.json')}}}
    def tearDown(self):self.tmp.cleanup()
    def test_no_receipt_no_activation(self):
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,{})
        self.assertFalse(scope.admit(self.root,{},self.state))
    def test_registered_independent_engineering_does_not_restart_TR12(self):
        self.assertTrue(scope.admit(self.root,self.config,self.state));self.assertEqual(self.state['status'],'stopped_by_user')
        self.assertEqual(scope.seconds(self.root,self.config,self.state,900),900)
        with self.assertRaises(ValueError):scope.validate_stage(self.root,self.config,self.state,True,False)
    def test_user_stop_goal_completed_and_global_pause_win(self):
        for field in ('user_stop','completed'):
            self.state['engineering_scopes']['framework_efficiency_v2'][field]=True
            with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
            self.state['engineering_scopes']['framework_efficiency_v2'].pop(field)
        self.state['current_user_pause']={'reason':'direct stop'}
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
    def test_source_or_workload_change_rejected(self):
        self.config['framework_v2_acceptance']['write_read_MiB_per_second']=16
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
        self.config['framework_v2_acceptance']['write_read_MiB_per_second']=4
        (self.root/'candidate.py').write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
    def test_actual_generated_runner_uses_prospective_budget_only_for_registered_job(self):
        source=(V2/'patches/route/scripts/run_experiment.py').read_text(encoding='utf-8')
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='allowed_seconds')
        env={'ROOT':self.root};exec(ast.get_source_segment(source,node),env)
        policy={'budget':{'cpu_job_wall_hours_max':1,'cpu_job_wall_hours_reserved_final':1},'execution':{'job_wall_hours_max':1}}
        self.state['budget_used']={'cpu_job_wall_hours':100}
        with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':scope}):
            self.assertEqual(env['allowed_seconds'](policy,self.state,False,900,'cpu',config=self.config),900)
            self.assertEqual(env['allowed_seconds'](policy,self.state,False,900,'cpu',config={}),0)
    def test_failure_requires_bound_mitigation_before_resume(self):
        p=self.root/'runs/run';p.mkdir(parents=True);(p/'attempts.json').write_text(json.dumps([{'attempt':1,'exit_code':1}]))
        with self.assertRaises(ValueError):scope.validate_stage(self.root,self.config,self.state,False,False,new=False,run_id='run')
        (self.root/'mitigation.json').write_text('root cause and fixed code test')
        self.state['engineering_scopes']['framework_efficiency_v2']['mitigations']={'run':{'prior_attempt':1,'path':'mitigation.json','sha256':hashlib.sha256((self.root/'mitigation.json').read_bytes()).hexdigest()}}
        self.assertTrue(scope.validate_stage(self.root,self.config,self.state,False,False,new=False,run_id='run'))
