"""Targeted engineering admission/ACK tests; no full replay or server calls."""
from pathlib import Path
import ast,base64,hashlib,importlib.util,json,os,subprocess,sys,tempfile,threading,time,types,unittest,zipfile
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
V2=ROOT/'research/framework_optimization/v2';sys.path[:0]=[str(ROOT),str(V2/'tests')]
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
scope=load('performance_scope_test',OUT/'performance-route/ptcg_lab/framework_v2_scope.py')
outbox=load('ptcg_lab.performance_outbox_contract',OUT/'server_archive_outbox.py')
network=load('ptcg_lab.performance_network_contract',OUT/'server_network_archive.py');network.ArchiveOutbox=outbox.ArchiveOutbox
import test_scope
test_scope.scope=scope
class AdmissionTests(test_scope.ScopeTests):
    def setUp(self):
        super().setUp();spec=self.config['framework_v2_acceptance'];spec['engineering_window_seconds']=4800
        spec.update(kind='fixed_replay_comparison',case='baseline4',repeat=0)
        self.config.update(no_training_updates=False,new_scientific_training=False,disposable_engineering_replay=True)
        proof=self.root/'CPU.json';proof.write_text(json.dumps(dict(full_state_exact=True,actual_exit_code=0,pending_decisions=104)))
        p=self.root/'receipt.json';r=json.loads(p.read_text());r.update(engineering_window_seconds=4800,
            CPU_acceptance_evidence={'path':'CPU.json','sha256':hashlib.sha256(proof.read_bytes()).hexdigest()},
            workload_sha256=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':')).encode()).hexdigest())
        p.write_text(json.dumps(r));self.state['engineering_scopes']['framework_efficiency_v2']['receipt_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    def test_CPU_gate_and_honest_engineering_classification_required(self):
        self.assertTrue(scope.admit(self.root,self.config,self.state))
        self.config['no_training_updates']=True
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
        self.config['no_training_updates']=False;(self.root/'CPU.json').write_text('changed gate')
        with self.assertRaises(ValueError):scope.admit(self.root,self.config,self.state)
    def test_global_scientific_terminal_status_preserved(self):
        source=(OUT/'performance-route/scripts/run_experiment.py').read_text(encoding='utf-8');tree=ast.parse(source)
        assignments=[n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='scientific_status' for t in n.targets)]
        node=assignments[0];statement=compile(ast.Module(body=[node],type_ignores=[]),'real-status-assignment','exec')
        env=dict(state={'status':'stopped_by_user'},framework_admit=lambda *a:True,ROOT=self.root,config={})
        exec(statement,env);self.assertEqual(env['scientific_status'],'stopped_by_user')
        env['framework_admit']=lambda *a:False;exec(statement,env);self.assertEqual(env['scientific_status'],'running')
class ArchiveTests(unittest.TestCase):
    def setUp(self):
        parent=OUT/'contract-test-work';parent.mkdir(exist_ok=True);self.tmp=tempfile.TemporaryDirectory(dir=parent)
        self.base=Path(self.tmp.name).resolve();assert self.base.is_relative_to(OUT)
        self.outer=self.base/'outer-run-acceptance';self.outer.mkdir();self.inner=self.outer/'case/job';self.inner.mkdir(parents=True)
        (self.outer/'ticket.json').write_text(json.dumps(dict(framework_v2_approved=True,run_id=self.outer.name,lease_epoch=9)))
        (self.outer/'training-manifest.raw.json').write_text(json.dumps(dict(framework_v2_approved=True,engineering_only=True,framework_v2_acceptance={'kind':'fixed_replay_comparison'})))
        self.data=b'original fixed engineering bytes\n'*64;self.digest=hashlib.sha256(self.data).hexdigest();(self.inner/'sample.bin').write_bytes(self.data)
    def tearDown(self):self.tmp.cleanup()
    def reader(self):
        return types.SimpleNamespace(sha256=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest(),open=lambda p:Path(p).open('rb'))
    def test_real_network_drain_uses_only_remaining_immutable_ticket_time(self):
        source=(OUT/'server_performance_replay.py').read_text(encoding='utf-8')
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='drain_with_ticket')
        seen=[];clock=types.SimpleNamespace(time=lambda:1000.)
        env=dict(os=types.SimpleNamespace(environ={'PTCG_JOB_DEADLINE_UNIX':'2300'}),time=clock,guard=lambda:None)
        exec(compile(ast.Module(body=[node],type_ignores=[]),'actual-ticket-drain','exec'),env)
        env['drain_with_ticket'](types.SimpleNamespace(drain=lambda **kw:seen.append(kw)))
        self.assertEqual(seen,[dict(maximum_wait=1300.)])
        env['os'].environ['PTCG_JOB_DEADLINE_UNIX']='999'
        with self.assertRaises(TimeoutError):env['drain_with_ticket'](types.SimpleNamespace(drain=lambda **kw:seen.append(kw)))
        self.assertEqual(len(seen),1)
    def test_real_receive_ACK_and_case_namespaces(self):
        from ptcg_lab.archive_compressed import receive_compressed_object,verify_archive
        received=self.base/'received';errors=[];stop=threading.Event()
        producer=outbox.ArchiveOutbox(self.outer,self.outer.name,9)
        def receiver():
            try:
                while not stop.is_set():
                    for row in producer.pending(16)['objects']:
                        raw=(self.outer/row['object']).read_bytes()
                        ack=receive_compressed_object(received,row['run_id'],row['lease_epoch'],row['sequence'],row['object'],row['sha256'],row['bytes'],[raw])
                        verify_archive(received,ack);producer.accept_ack(ack)
                    time.sleep(.01)
            except BaseException as e:errors.append(repr(e))
        thread=threading.Thread(target=receiver);thread.start()
        def guard():
            if errors:raise RuntimeError(errors)
        row=dict(run_id='job',lease_epoch=1,sequence=0,object='sample.bin',sha256=self.digest,bytes=len(self.data))
        original_identity=((self.inner/'sample.bin').stat().st_ino,(self.inner/'sample.bin').stat().st_ctime_ns)
        try:
            for case in ['baseline4-0','candidate4-0']:
                transport=network.NetworkTransport(self.inner,self.outer,self.outer.name,9,case,self.reader(),stop=guard)
                ack=transport([row],guard)[0]
                self.assertEqual(ack['actual_outer_transfer_ACK']['run_id'],self.outer.name)
                self.assertEqual(ack['sha256'],self.digest);self.assertEqual(transport.stats['real_network_ACKs'],1)
            self.assertEqual(len(producer.records()),2)
            self.assertEqual(producer.pending(1)['pending_objects'],0)
            self.assertEqual(((self.inner/'sample.bin').stat().st_ino,(self.inner/'sample.bin').stat().st_ctime_ns),original_identity)
        finally:stop.set();thread.join(timeout=3)
        self.assertFalse(errors)
    def test_extended_alias_requires_exact_engineering_ticket(self):
        producer=outbox.ArchiveOutbox(self.outer,self.outer.name,9)
        relative=f'framework-v2-objects/baseline4-0/{self.digest}.bin'
        self.assertTrue(producer._allowed(relative));self.assertFalse(producer._allowed('../sample.bin'))
        (self.outer/'ticket.json').write_text(json.dumps(dict(framework_v2_approved=False)))
        self.assertFalse(producer._allowed(relative))
    def test_wrong_existing_alias_and_unapproved_readonly_source_rejected(self):
        path=self.outer/f'framework-v2-objects/baseline4-0/{self.digest}.bin';path.parent.mkdir(parents=True);path.write_bytes(b'bad')
        t=network.NetworkTransport(self.inner,self.outer,self.outer.name,9,'baseline4-0',self.reader())
        with self.assertRaises(ValueError):t([dict(run_id='job',lease_epoch=1,sequence=0,object='sample.bin',sha256=self.digest,bytes=len(self.data))],lambda:None)
        with self.assertRaises(ValueError):network.NetworkTransport(self.base,self.outer,self.outer.name,9,'cpu-recovery',self.reader())
    def test_actual_raw_blob_manifest_and_original_chunk_contract(self):
        source=(OUT/'performance-route/ptcg_lab/server_trial.py').read_text(encoding='utf-8')
        statement=next(n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
            and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='update'
            and any(k.arg=='files' for k in n.value.keywords))
        env=dict(manifest={},originals={self.digest:self.inner/'sample.bin'},mapping=[])
        exec(compile(ast.Module(body=[statement],type_ignores=[]),'real-manifest-builder','exec'),env)
        item=env['manifest']['files'][0];self.assertEqual(item['expanded_bytes'],0)
        tree=ast.parse((ROOT/'ptcg_lab/server_environment_agent.py').read_text(encoding='utf-8'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='chunk')
        context=dict(ROOT=self.outer,hashlib=hashlib,os=os)
        exec(compile(ast.Module(body=[node],type_ignores=[]),'original-real-chunk','exec'),context)
        target=self.outer/'chunk-test.raw'
        with target.open('w+b') as stream:
            owner=types.SimpleNamespace(manifest=env['manifest'],reserved_future=64,
                staged=dict(index=0,bytes=0,stream=stream,hash=hashlib.sha256()),admit=lambda root,growth:None)
            result=context['chunk'](owner,dict(index=0,offset=0,sha256=self.digest),self.data)
            self.assertEqual(result['offset'],len(self.data))
            stream.seek(0);self.assertEqual(stream.read(),self.data)
    def test_actual_replay_preparation_uses_complete_original_summary(self):
        source=(OUT/'server_performance_replay.py').read_text(encoding='utf-8')
        node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='run_one')
        from ptcg_lab.archive_prefix import compact_record
        from ptcg_lab.bounded_io import WriteContext
        from ptcg_lab.io import atomic_json
        import shutil
        public=dict(series_id=471,learner_seat=0,policy_version=11,statuses=['DONE','DONE'],rewards=[1,-1],
            assignment={'fixed':True,'opponent_id':'public-unit-fixture'},trajectory_path='rollouts/v0011-s000471.pt',trajectory_sha256=self.digest)
        raw=json.dumps(public).encode();seen=[]
        class Prepared(Exception):pass
        def fixture():raise Prepared('Input preparation reached model boundary')
        env=dict(ROOT=self.base,V2=self.base/'benchmark',RETAINED_HDD1_BYTES=0,guard=lambda:None,
            Path=Path,tempfile=tempfile,time=time,shutil=shutil,os=os,json=json,WriteContext=WriteContext,atomic_json=atomic_json,
            read_reference=lambda key:raw,full_hash=lambda p:(hashlib.sha256(Path(p).read_bytes()).hexdigest(),Path(p).stat().st_size),
            compact_record=lambda row,h:(seen.append(row),compact_record(row,h))[1],real_fixture=fixture)
        exec(compile(ast.Module(body=[node],type_ignores=[]),'actual-replay-preparation','exec'),env)
        (env['V2']).mkdir()
        row=dict(series_id=471,summary={'trajectory_path':public['trajectory_path']},summary_key='summary-471')
        with patch.dict(os.environ,{'PTCG_JOB_DEADLINE_UNIX':str(time.time()+30)}):
            with self.assertRaises(Prepared):env['run_one']('baseline4',0,{},None,[(row,self.data)])
        self.assertEqual(seen,[public])
def packet():
    config=json.loads((OUT/'performance-baseline4-0.config.prepared.json').read_text(encoding='utf-8'));path=OUT/'performance-route/ptcg_lab/server_trial.py'
    nodes=[n for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name in ('remote_source_files','trial_source_files')]
    fake=types.ModuleType('ptcg_lab.framework_v2_scope');fake.admit=lambda *a:True
    env={'__name__':'ptcg_lab.performance_packet_test','__package__':'ptcg_lab','Path':Path,
        'read_json':lambda p:json.loads(Path(p).read_text(encoding='utf-8')),'sha256':lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    with patch.dict(sys.modules,{'ptcg_lab.framework_v2_scope':fake}):files=env['trial_source_files'](ROOT,ROOT,config)
    for p in (OUT/'performance-route/ptcg_lab').glob('*.py'):
        name='ptcg_lab/'+p.name
        if name in files:files[name]=p.read_bytes()
    wrapper=b'from ptcg_lab.server_trial_worker import main\nmain()\n';files.update({'training_check.py':wrapper,'training_worker.py':wrapper})
    for n,d in files.items():compile(d,n,'exec')
    uploads=json.loads((OUT/'performance-upload-list.json').read_text(encoding='utf-8'))
    manifest=dict(schema_version=1,mode='journal_io_check',files=[dict(file=r['sha256']+'.blob',sha256=r['sha256'],bytes=r['bytes'],expanded_bytes=0) for r in uploads],
        file_map=[{k:r[k] for k in ['path','sha256','bytes']} for r in uploads],existing_restore_source=config['existing_restore_source'],
        engineering_only=True,model_selection_forbidden=True,no_training_updates=False,new_scientific_training=False,
        online_archive_enabled=True,archive_storage_codec='gzip',server_resource_profile=config['server_resource_profile'],
        framework_v2_acceptance=config['framework_v2_acceptance'],framework_v2_approved=True)
    raw=json.dumps(manifest,indent=2).encode();payload={n:{'base64':base64.b64encode(d).decode(),'sha256':hashlib.sha256(d).hexdigest()} for n,d in files.items()}
    frame=dict(sequence=999999999,operation='initialize',mode='journal_io_check',project_id=config['project_id'],
        run_id='20261029T235959Z_framework-v2-network-baseline4-0_ffffff',unit='ptcg-hybrid-trial-ffffff-999999999.service',lease_epoch=999999999,
        deadline_unix=9999999999.999999,files=payload,agent_sha256='f'*64,manifest_sha256=hashlib.sha256(raw).hexdigest(),manifest_base64=base64.b64encode(raw).decode(),gpu_index=None,gpu_uuid=None)
    count=len(json.dumps(frame,separators=(',',':')).encode()+b'\n');assert count<2**20,(count,2**20)
    with tempfile.TemporaryDirectory(dir=OUT) as directory:
        p=Path(directory)/'source.zip'
        with zipfile.ZipFile(p,'w') as z:
            for n,d in files.items():z.writestr(n,d)
        r=subprocess.run([sys.executable,'-B','-c','import sys;sys.path.insert(0,sys.argv[1]);import ptcg_lab.framework_v2_performance,ptcg_lab.server_trial_worker,ptcg_lab.archive_outbox',str(p)],capture_output=True,text=True,timeout=45,env={**os.environ,'CUDA_VISIBLE_DEVICES':''})
        assert r.returncode==0,r.stderr
        # Exercise the real data/feature/model/optimizer boundary from a fully
        # extracted exact packet. Import-only smoke tests cannot see data-file
        # dependencies such as public_cg/metadata.json.
        import shutil
        project=Path(directory)/'physical-project';control=project/'new-job/control';control.mkdir(parents=True)
        for name,data in files.items():
            path=control/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        shutil.copyfile(ROOT/'ptcg_lab/public_cg/metadata.json',project/'original-catalog.json')
        fixture=json.loads((V2/'reports/FIXTURE.json').read_text(encoding='utf-8'))
        parent=ROOT/fixture['parent']['archive_root']/fixture['parent']['archive_relative']
        code='''import sys,json,hashlib,gzip,types,torch
from pathlib import Path
project=Path(sys.argv[1]);control=project/'new-job/control';sys.path.insert(0,str(control))
torch.set_num_threads(2);torch.set_num_interop_threads(1)
from ptcg_lab.framework_v2_performance import prepare_public_catalog
catalog=project/'original-catalog.json';reader=types.SimpleNamespace(open=lambda p:Path(p).open('rb'),sha256=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest())
prepare_public_catalog(project,project/'new-job',dict(source_path='original-catalog.json',sha256=reader.sha256(catalog),bytes=catalog.stat().st_size),reader)
from ptcg_lab.rl_core import RLFeatures,UNUSED,optimizer_for,evaluate_decisions
features=RLFeatures(Path(sys.argv[2]));sample=torch.load(sys.argv[3],map_location='cpu',weights_only=False)
from ptcg.rl.model import PTCGTransformer,arch_from_state_dict
actor=PTCGTransformer(**arch_from_state_dict(sample['model'],heads=8),critic='blind');actor.load_state_dict(sample['model'],strict=True);actor.eval()
for name,p in actor.named_parameters():
 if name.startswith(UNUSED):p.requires_grad_(False)
optimizer=optimizer_for(actor,1e-5,1e-4)
with gzip.open(sys.argv[4],'rb') as stream:parent=torch.load(stream,map_location='cpu',weights_only=False)
optimizer.load_state_dict(parent['optimizer'])
assert all(torch.equal(v,parent['model'][k]) for k,v in actor.state_dict().items())
with torch.no_grad():logp,values,entropy=evaluate_decisions(actor,sample['fixture'],features.b.STOP)
lp=float((logp-torch.as_tensor(sample['fixture_logp'],dtype=logp.dtype)).abs().max());val=float((values-torch.as_tensor(sample['fixture_values'],dtype=values.dtype)).abs().max())
assert lp<=1e-4 and val<=2e-4 and torch.isfinite(entropy).all(),(lp,val)
print(json.dumps(dict(passed=True,exact_physical_packet=True,public_catalog_exact=True,real_model_tensors=len(actor.state_dict()),real_optimizer_states=len(optimizer.state),fixture_decisions=len(sample['fixture']),logp_max_abs=lp,value_max_abs=val,optimizer_steps=0,scientific_decision_credit=0)))
'''
        r=subprocess.run([sys.executable,'-B','-c',code,str(project),str(ROOT/'agents/frozen/ppo-zero-anchor'),
            str(ROOT/'runs/20261028T093904Z_tr12-full-state-tail_e16975/current-endpoint-numeric-reference.pt'),str(parent)],
            capture_output=True,text=True,timeout=60,env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2','MKL_CBWR':'COMPATIBLE'})
        assert r.returncode==0,r.stderr
        physical=json.loads(r.stdout)
    # The entire optimizer loop is reused as AST-identical computation.
    old=ast.parse((V2/'benchmarks/pipeline.py').read_text(encoding='utf-8'))
    new=ast.parse((OUT/'server_performance_replay.py').read_text(encoding='utf-8'))
    def ppo_loop(tree):return next(n for n in ast.walk(tree) if isinstance(n,ast.For) and ast.unparse(n.target)=='epoch')
    selfsame=ast.dump(ppo_loop(old),include_attributes=False)==ast.dump(ppo_loop(new),include_attributes=False);assert selfsame
    return dict(source_files=len(files),initialize_frame_bytes=count,margin_bytes=2**20-count,
        exact_packet_import_passed=True,physical_model_optimizer_forward=physical,optimizer_loop_AST_identical=True,local_six_group_replay_repeated=False,
        source_sha256={n:hashlib.sha256(d).hexdigest() for n,d in files.items()})
if __name__=='__main__':
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(AdmissionTests),unittest.defaultTestLoader.loadTestsFromTestCase(ArchiveTests)])
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    proof=packet();proof['targeted_tests_passed']=result.testsRun
    (OUT/'performance-route-tests.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='source_sha256'}))
