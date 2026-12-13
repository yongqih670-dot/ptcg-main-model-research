"""Prepare opt-in real-network replay tickets after the passed CPU gate."""
from pathlib import Path
import copy,difflib,hashlib,json
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def change(s,a,b):
    assert s.count(a)==1,a[:120]
    return s.replace(a,b)
cpu_manifest=read(OUT/'CANDIDATE_MANIFEST.json');outputs={}
for name,digest in cpu_manifest['integration_targets'].items():
    p=OUT/'before-performance-activation'/name if (OUT/'performance-route-installed.json').exists() else ROOT/name
    assert sha(p)==digest,name;outputs[name]=p.read_text(encoding='utf-8')
name='ptcg_lab/framework_v2_scope.py';s=outputs[name]
s=change(s,"    if (spec.get('full_parent_sha256'),spec.get('full_parent_bytes'))!=(source.get('sha256'),source.get('bytes')):",
    "    if spec.get('kind')=='checkpoint_difference' and (spec.get('full_parent_sha256'),spec.get('full_parent_bytes'))!=(source.get('sha256'),source.get('bytes')):")
s=change(s,"spec.get('kind')!='checkpoint_difference'","spec.get('kind') not in ('checkpoint_difference','fixed_replay_comparison')")
needle="    if receipt.get('candidate_manifest_sha256')!=spec.get('candidate_manifest_sha256'):"
s=change(s,needle,"""    if spec['kind']=='fixed_replay_comparison':
        proof=receipt['CPU_acceptance_evidence'];p=_inside(root,proof['path'])
        if _sha(p)!=proof['sha256']:raise ValueError('Passed CPU gate changed')
        accepted=_read(p)
        if accepted.get('full_state_exact') is not True or accepted.get('actual_exit_code')!=0 or accepted.get('pending_decisions')!=104:
            raise ValueError('Complete real CPU recovery gate absent')
        if spec.get('case') not in ('baseline4','candidate4') or spec.get('repeat') not in (0,1):raise ValueError('Unregistered performance case')
        if config.get('no_training_updates') is not False or config.get('new_scientific_training') is not False or config.get('disposable_engineering_replay') is not True:
            raise ValueError('Replay optimizer updates must be honestly classified as engineering')
"""+needle)
s+='''\n\ndef upload_inputs(root,config,state):
    receipt=admit(root,config,state);spec=config['framework_v2_acceptance']
    if not receipt or spec['kind']!='fixed_replay_comparison':raise ValueError('Exact replay admission absent')
    if spec.get('input_source_job'):return {},[]
    p=_inside(root,spec['upload_list_path'])
    if _sha(p)!=spec['upload_list_sha256']:raise ValueError('Pinned missing-only upload list changed')
    sources={};mapping=[]
    for row in _read(p):
        path=_inside(root,row['local_path'])
        if path.stat().st_size!=row['bytes'] or _sha(path)!=row['sha256']:raise ValueError('Recovered raw input differs')
        sources[row['sha256']]=path
        mapping.append({k:row[k] for k in ['path','sha256','bytes']})
    return sources,mapping
'''
outputs[name]=s
name='scripts/run_experiment.py';s=outputs[name]
s=change(s,"        state.update(status='running',active_run_id=run.name,updated_at=utcnow())",
    "        scientific_status=state['status'] if framework_admit(ROOT,config,state) else 'running'\n        state.update(status=scientific_status,active_run_id=run.name,updated_at=utcnow())")
outputs[name]=s
name='ptcg_lab/shared_server_safety.py';s=outputs[name]
s=change(s,"if not receipt or config.get('engineering_only') is not True or config.get('no_training_updates') is not True or config.get('workers')!=1:",
    "if not receipt or config.get('engineering_only') is not True or config.get('workers')!=1 or (config['framework_v2_acceptance']['kind']=='checkpoint_difference' and config.get('no_training_updates') is not True):")
outputs[name]=s
name='ptcg_lab/server_trial_agent.py';s=outputs[name]
s=change(s,"or engineering_preview.get('no_training_updates') is not True\n                            or spec.get('kind')!='checkpoint_difference' or spec.get('write_read_MiB_per_second')!=4",
    "or spec.get('kind') not in ('checkpoint_difference','fixed_replay_comparison')\n                            or (spec['kind']=='checkpoint_difference' and engineering_preview.get('no_training_updates') is not True)\n                            or (spec['kind']=='fixed_replay_comparison' and engineering_preview.get('new_scientific_training') is not False)\n                            or spec.get('write_read_MiB_per_second')!=4")
s=change(s,"or spec.get('engineering_only') is not True or spec.get('kind')!='checkpoint_difference'",
    "or spec.get('engineering_only') is not True or spec.get('kind') not in ('checkpoint_difference','fixed_replay_comparison')")
s=change(s,"expected=2*sum(r['bytes'] for r in spec['required_references'])+spec['full_parent_bytes']+386*2**20",
    "expected=spec['expected_minimum_growth_bytes'] if spec['kind']=='fixed_replay_comparison' else 2*sum(r['bytes'] for r in spec['required_references'])+spec['full_parent_bytes']+386*2**20")
outputs[name]=s
name='ptcg_lab/server_trial.py';s=outputs[name]
needle="        files['ptcg_lab/framework_v2_checkpoint.py']=worker.encode()\n"
s=change(s,needle,needle+'''        if config['framework_v2_acceptance']['kind']=='fixed_replay_comparison':
            # This exact CPU-only path does not execute the native/GPU roles.
            for name in ('train_ppo.py','rl_sampling.py','rl_collector.py','rl_engine_worker.py','rl_league.py','sampling_parity.py','scientific_resume.py','hybrid_continue.py','hybrid_credit_analysis.py','volume_extension.py','volume_tail.py','continuous_mainline.py','continuous_archive_accept.py','cpu_sampling_scope.py','fresh_experiment.py','gradient_diagnostic.py','gpu_restore.py','framework_v2_checkpoint.py'):
                files.pop('ptcg_lab/'+name,None)
            for p in (work/'source/fo_v2').glob('*.py'):files['ptcg_lab/fo_v2/'+p.name]=p.read_bytes()
            directory=project/'research/autonomy/engineering/framework-v2-server-20261029'
            files['ptcg_lab/framework_v2_performance.py']=(directory/'server_performance_replay.py').read_bytes()
            files['ptcg_lab/framework_v2_network.py']=(directory/'server_network_archive.py').read_bytes()
            files['ptcg_lab/archive_outbox.py']=(directory/'server_archive_outbox.py').read_bytes()
''')
needle="        manifest['framework_v2_approved']=True\n"
s=change(s,needle,needle+'''        if config['framework_v2_acceptance']['kind']=='fixed_replay_comparison':
            from .framework_v2_scope import upload_inputs
            originals,mapping=upload_inputs(project,config,read_json(project/'research/autonomy/state.json'))
            manifest.update(files=[{'file':digest+'.blob','sha256':digest,'bytes':path.stat().st_size,'expanded_bytes':0} for digest,path in originals.items()],
                file_map=mapping,online_archive_enabled=True,archive_storage_codec='gzip',
                no_training_updates=False,new_scientific_training=False,disposable_engineering_replay=True)
''')
s=change(s,"                    if manifest.get('framework_v2_acceptance'):\n                        archive_small('framework-v2-result.json','framework-v2-result.json')\n                        archive_small('framework-v2-fresh-result.json','framework-v2-fresh-result.json')",
    "                    if manifest.get('framework_v2_acceptance'):\n                        if manifest['framework_v2_acceptance']['kind']=='fixed_replay_comparison':\n                            archive_small('framework-v2-performance-warm.json','framework-v2-performance-warm.json',maximum=2*2**20)\n                            archive_small('framework-v2-performance-cold.json','framework-v2-performance-cold.json')\n                            if manifest['framework_v2_acceptance'].get('prior_CPU_recovery'):archive_small('framework-v2-prior-CPU-archive.json','framework-v2-prior-CPU-archive.json')\n                        else:\n                            archive_small('framework-v2-result.json','framework-v2-result.json')\n                            archive_small('framework-v2-fresh-result.json','framework-v2-fresh-result.json')")
outputs[name]=s
name='ptcg_lab/server_trial_worker.py';s=outputs[name]
start=s.index("        elif mode=='journal_io_check' and manifest.get('framework_v2_acceptance'):")
end=s.index("        elif mode=='journal_io_check':",start)
old=s[start:end];keep=old.replace("        elif mode=='journal_io_check' and manifest.get('framework_v2_acceptance'):","        elif mode=='journal_io_check' and manifest.get('framework_v2_acceptance'):")
branch='''        elif mode=='journal_io_check' and manifest.get('framework_v2_acceptance',{}).get('kind')=='fixed_replay_comparison':
            if ticket.get('framework_v2_approved') is not True:raise ValueError('Performance case not admitted')
            spec=manifest['framework_v2_acceptance']
            command=[python,'-B','-m','ptcg_lab.framework_v2_performance','--ticket',str(ticket_path),'--case',spec['case'],'--repeat',str(spec['repeat'])]
            began=time.monotonic();execute(command,deadline-100);warm_elapsed=time.monotonic()-began
            began=time.monotonic();execute(command+['--cold'],deadline-80);cold_elapsed=time.monotonic()-began
            warm=read_json(job/'framework-v2-performance-warm.json');cold=read_json(job/'framework-v2-performance-cold.json')
            if not warm.get('complete') or not cold.get('complete') or not cold.get('passed') or not cold.get('two_complete_points') or warm.get('successful_first_epoch_decisions')!=8203 or warm.get('complete_BO3')!=48:
                raise ValueError('Fixed same-workload replay or full cold recovery failed')
            metrics={'at':utcnow(),'complete':True,'engineering_only':True,'framework_v2_fixed_replay_accepted':True,
                'case':spec['case'],'repeat':spec['repeat'],'scientific_decision_credit':0,
                'disposable_engineering_PPO_updates':1,'new_scientific_training_updates':0,
                'actual_warm_subprocess_seconds':warm_elapsed,'actual_cold_subprocess_seconds':cold_elapsed,
                'same_input_ready_worker_plus_cold_seconds':warm_elapsed+cold_elapsed-warm['prior_CPU_archive_seconds_excluded_from_comparison'],
                'shared_prior_CPU_archive_seconds':warm['prior_CPU_archive_seconds_excluded_from_comparison'],
                'final_model_optimizer_digest':warm['final_model_optimizer_digest'],'final_RNG_digest':warm['final_RNG_digest'],
                'complete_BO3':48,'successful_first_epoch_decisions':8203,
                'full_state_exact_restore':warm['full_state_exact_restore'],'two_cold_points_exact':cold['two_complete_points'],
                'maximum_reliable_commit_gap_seconds':warm['maximum_reliable_commit_gap_seconds'],
                'phases_seconds':warm['phases_seconds'],'transport':warm['transport'],
                'model_selection_forbidden':True,'promotion_eligible':False,'GPU_AMP_native_parallel_acceptance':False}
'''
s=s[:start]+branch+keep+s[end:];outputs[name]=s
directory=OUT/'performance-route'
for name,s in outputs.items():
    compile(s,name,'exec');p=directory/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(s.encode())
derived=copy.deepcopy(cpu_manifest)
derived.update(derived_from_CPU_accepted_route_manifest_sha256=sha(OUT/'CANDIDATE_MANIFEST.json'),
    fixed_replay_scope='same48completeBO3/8203decisions; disposable engineering PPO only; true controller network ACKs',
    production_applied=False,server_job_started=False)
derived['integration_targets']={n:sha(directory/n) for n in outputs}
for name in ['server_performance_replay.py','server_network_archive.py','server_archive_outbox.py','performance-fixture.json','performance-upload-list.json']:
    p=OUT/name;derived['source_files'][p.relative_to(ROOT).as_posix()]=sha(p)
derived['source_files']['ptcg_lab/public_cg/metadata.json']=sha(ROOT/'ptcg_lab/public_cg/metadata.json')
(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json').write_text(json.dumps(derived,indent=2)+'\n',encoding='utf-8')
original_config=read(OUT/'checkpoint-config.json');config=copy.deepcopy(original_config)
config.update(check_wall_seconds=4800,no_training_updates=False,new_scientific_training=False,disposable_engineering_replay=True)
prior=read(ROOT/'runs/20261029T142555Z_framework-v2-checkpoint-difference_fdf744/remote-job.json')
config['framework_v2_acceptance']=dict(candidate_manifest_path=(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json').relative_to(ROOT).as_posix(),
    candidate_manifest_sha256=sha(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json'),engineering_only=True,
    kind='fixed_replay_comparison',case='baseline4',repeat=0,engineering_window_seconds=4800,
    write_read_MiB_per_second=4,input_manifest_sha256=sha(OUT/'performance-fixture.json'),
    upload_list_path=(OUT/'performance-upload-list.json').relative_to(ROOT).as_posix(),
    upload_list_sha256=sha(OUT/'performance-upload-list.json'),forecast_growth_bytes=12*2**30,
    expected_minimum_growth_bytes=8*2**30,external_writer_reservation_bytes=64*2**20,
    scientific_decision_credit=0,fixed_replay_parent_sha256=read(OUT/'performance-fixture.json')['references'][0]['sha256'],
    public_catalog_reference={'source_path':'jobs/20261028T120947Z_tr12-volume-segment-002-timed_f86562/control/ptcg_lab/public_cg/metadata.json',
        'sha256':sha(ROOT/'ptcg_lab/public_cg/metadata.json'),'bytes':(ROOT/'ptcg_lab/public_cg/metadata.json').stat().st_size},
    prior_CPU_recovery={k:prior[k] for k in ['run_id','lease_epoch','identity','unit']})
(OUT/'performance-baseline4-0.config.prepared.json').write_text(json.dumps(config,indent=2)+'\n',encoding='utf-8')
protocol=dict(status='prepared_not_started',repeats=2,rotation=[['baseline4',0],['candidate4',0],['candidate4',1],['baseline4',1]],
    complete_BO3_per_case=48,successful_first_epoch_decisions_per_case=8203,scientific_decision_credit=0,
    primary_engineering_metric='same-input-ready server worker+independent two-point cold restore; includes input read/staging,model initialization,PPO,checkpoint,capacity,hash,actual network receive and ACK',
    one_time_input_delivery_and_prior_CPU_archive_costs='measured separately and included in total project accounting; not silently amortized into a favorable arm',
    actual_network_byte_delivery=True,CPU_cores=3,memory_GiB=32,read_write_configuration_MiB=4,
    GPU_AMP_native_environment_stepping=False,window_seconds_per_new_ticket=4800,
    numeric_thresholds={'logp':1e-4,'value':2e-4},stage_totals_overlap_and_cannot_be_summed=True)
(OUT/'PERFORMANCE_PROTOCOL.json').write_text(json.dumps(protocol,indent=2)+'\n',encoding='utf-8')
diff=''.join(''.join(difflib.unified_diff((ROOT/n).read_text(encoding='utf-8').splitlines(True),s.splitlines(True),fromfile='a/'+n,tofile='b/'+n)) for n,s in outputs.items())
(OUT/'performance-route.diff').write_text(diff,encoding='utf-8')
print({'prepared_performance_targets':len(outputs),'window_seconds':4800,'cases':4,'current_production_source_unchanged':True})
