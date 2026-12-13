"""Targeted tests of the derived window, scope and exact source packet."""
from pathlib import Path
import ast,base64,hashlib,importlib.util,json,sys,tempfile,types,unittest,zipfile,subprocess,os
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];V2=ROOT/'research/framework_optimization/v2'
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
sys.path[:0]=[str(ROOT),str(V2/'tests')]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
scope=module('controller_framework_scope',OUT/'route/ptcg_lab/framework_v2_scope.py')
import test_scope
test_scope.scope=scope
class ScopeTests(test_scope.ScopeTests):
    def setUp(self):
        super().setUp();self.config['framework_v2_acceptance']['engineering_window_seconds']=2400
        p=self.root/'receipt.json';r=json.loads(p.read_text());r['engineering_window_seconds']=2400
        r['workload_sha256']=hashlib.sha256(json.dumps(self.config['framework_v2_acceptance'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        p.write_text(json.dumps(r));self.state['engineering_scopes']['framework_efficiency_v2']['receipt_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    def test_derived_window_bound_to_receipt(self):
        self.assertEqual(scope.seconds(self.root,self.config,self.state,2400),2400)
        with self.assertRaises(ValueError):scope.seconds(self.root,self.config,self.state,2401)
        self.config['framework_v2_acceptance']['engineering_window_seconds']=3600
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
class AgentWindowTests(unittest.TestCase):
    def test_real_remote_branch_limits_only_exact_CPU_role(self):
        tree=ast.parse((OUT/'route/ptcg_lab/server_trial_agent.py').read_text())
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and "p['mode']=='journal_io_check'" in ast.unparse(n.test).replace(' ',''))
        code=compile(ast.Module(body=[node],type_ignores=[]),'real-agent-window','exec')
        def run(spec,**extra):
            manifest=dict(framework_v2_acceptance=spec,framework_v2_approved=True,engineering_only=True,no_training_updates=True)
            manifest.update(extra);raw=json.dumps(manifest).encode();env=dict(base64=base64,hashlib=hashlib,json=json,maximum=900,
                p=dict(mode='journal_io_check',manifest_base64=base64.b64encode(raw).decode(),manifest_sha256=hashlib.sha256(raw).hexdigest()))
            exec(code,env);return env['maximum']
        valid=dict(kind='checkpoint_difference',write_read_MiB_per_second=4,engineering_window_seconds=2400)
        self.assertEqual(run(valid),2400)
        self.assertEqual(run(None),900)
        with self.assertRaises(ValueError):run({**valid,'write_read_MiB_per_second':16})
        with self.assertRaises(ValueError):run(valid,engineering_only=False)
def package():
    c=json.loads((OUT/'checkpoint-config.json').read_text());path=OUT/'route/ptcg_lab/server_trial.py'
    nodes=[n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('remote_source_files','trial_source_files')]
    fake=types.ModuleType('ptcg_lab.framework_v2_scope');fake.admit=lambda *a:True
    env={'__name__':'ptcg_lab.controller_package_review','__package__':'ptcg_lab','Path':Path,
        'read_json':lambda p:json.loads(Path(p).read_text(encoding='utf-8')),'sha256':lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':fake}):files=env['trial_source_files'](ROOT,ROOT,c)
    for p in (OUT/'route/ptcg_lab').glob('*.py'):
        name='ptcg_lab/'+p.name
        if name in files:files[name]=p.read_bytes()
    wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
    for name,data in files.items():compile(data,name,'exec')
    manifest={'schema_version':1,'mode':'journal_io_check','files':[],'file_map':[],
        'existing_restore_source':c['existing_restore_source'],'engineering_only':True,'model_selection_forbidden':True,
        'no_training_updates':True,'reserved_future_bytes':256*2**20,'server_resource_profile':c['server_resource_profile'],
        'framework_v2_acceptance':c['framework_v2_acceptance'],'framework_v2_approved':True}
    raw=json.dumps(manifest,indent=2).encode();payload={n:{'base64':base64.b64encode(d).decode(),'sha256':hashlib.sha256(d).hexdigest()} for n,d in files.items()}
    frame={'sequence':999999999,'operation':'initialize','mode':'journal_io_check','project_id':c['project_id'],
        'run_id':'20261029T235959Z_framework-v2-checkpoint-difference_ffffff','unit':'ptcg-hybrid-trial-ffffff-999999999.service',
        'lease_epoch':999999999,'deadline_unix':9999999999.999999,'files':payload,'agent_sha256':'f'*64,
        'manifest_sha256':hashlib.sha256(raw).hexdigest(),'manifest_base64':base64.b64encode(raw).decode(),'gpu_index':None,'gpu_uuid':None}
    size=len(json.dumps(frame,separators=(',',':')).encode()+b'\n');assert size<2**20,(size,2**20)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        archive=Path(tmp)/'source.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for n,d in files.items():z.writestr(n,d)
        code='import sys;sys.path.insert(0,sys.argv[1]);import ptcg_lab.framework_v2_checkpoint,ptcg_lab.server_trial_worker,ptcg_lab;assert sys.argv[1] in ptcg_lab.__file__;print("passed")'
        r=subprocess.run([sys.executable,'-B','-c',code,str(archive)],capture_output=True,text=True,timeout=45,env={**os.environ,'CUDA_VISIBLE_DEVICES':''})
        assert r.returncode==0,r.stderr
    return dict(source_files=len(files),initialize_frame_bytes=size,margin_bytes=2**20-size,
        exact_packet_import_passed=True,scope_stub_used_only_for_local_packet_measurement=True,
        server_job_started=False,source_sha256={n:hashlib.sha256(d).hexdigest() for n,d in files.items()})
if __name__=='__main__':
    tests=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(ScopeTests),unittest.defaultTestLoader.loadTestsFromTestCase(AgentWindowTests)])
    r=unittest.TextTestRunner(verbosity=1).run(tests)
    if not r.wasSuccessful():raise SystemExit(1)
    result=package();result['targeted_tests_passed']=r.testsRun
    (OUT/'derived-route-tests.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='source_sha256'}))
