"""Derive reviewed engineering-only route changes without altering delivery."""
from pathlib import Path
import ast,copy,difflib,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
V2=ROOT/'research/framework_optimization/v2'
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def replace(text,old,new):
    assert text.count(old)==1,old[:100]
    return text.replace(old,new)
base=read(V2/'reports/CANDIDATE_MANIFEST.json');outputs={}
for name,digest in base['integration_targets'].items():
    p=V2/'patches/route'/name;assert sha(p)==digest
    outputs[name]=p.read_text(encoding='utf-8')
name='ptcg_lab/server_trial.py';s=outputs[name]
s=replace(s,"worker=(work/'benchmarks/server_checkpoint_acceptance.py').read_text(encoding='utf-8')",
    "worker=(project/'research/autonomy/engineering/framework-v2-server-20261029/server_checkpoint_acceptance.py').read_text(encoding='utf-8')")
s=replace(s,'    if active_clock:maximum=86400.5\n',
    "    if active_clock:maximum=86400.5\n    if config.get('framework_v2_acceptance'):\n        from .framework_v2_scope import admit\n        admit(project,config,read_json(project/'research/autonomy/state.json'))\n        maximum=config['framework_v2_acceptance']['engineering_window_seconds']+.5\n")
s=replace(s,"if manifest.get('framework_v2_acceptance'):archive_small('framework-v2-result.json','framework-v2-result.json')",
    "if manifest.get('framework_v2_acceptance'):\n                        archive_small('framework-v2-result.json','framework-v2-result.json')\n                        archive_small('framework-v2-fresh-result.json','framework-v2-fresh-result.json')")
outputs[name]=s
name='ptcg_lab/server_trial_agent.py';s=outputs[name]
needle="            if TR12_acceptance:maximum=1800\n"
s=replace(s,needle,needle+'''            if p['mode']=='journal_io_check':
                raw_preview=base64.b64decode(p['manifest_base64'],validate=True)
                if hashlib.sha256(raw_preview).hexdigest()!=p['manifest_sha256']:raise ValueError('Engineering preview changed')
                engineering_preview=json.loads(raw_preview);spec=engineering_preview.get('framework_v2_acceptance')
                if spec:
                    if (engineering_preview.get('framework_v2_approved') is not True
                            or engineering_preview.get('engineering_only') is not True
                            or engineering_preview.get('no_training_updates') is not True
                            or spec.get('kind')!='checkpoint_difference' or spec.get('write_read_MiB_per_second')!=4
                            or type(spec.get('engineering_window_seconds')) is not int or spec['engineering_window_seconds']<=100
                            or p.get('gpu_index') is not None or p.get('gpu_uuid') is not None):
                        raise ValueError('Exact controller engineering window absent')
                    maximum=spec['engineering_window_seconds']
''')
outputs[name]=s
name='ptcg_lab/server_trial_worker.py';s=outputs[name]
s=replace(s,"            execute([python,'-B','-m','ptcg_lab.framework_v2_checkpoint','--ticket',str(ticket_path)],deadline-80)\n            report=read_json(job/'framework-v2-result.json')",
    "            command=[python,'-B','-m','ptcg_lab.framework_v2_checkpoint','--ticket',str(ticket_path)]\n            execute(command,deadline-100)\n            execute(command+['--fresh'],deadline-80)\n            report=read_json(job/'framework-v2-result.json')\n            cold=read_json(job/'framework-v2-fresh-result.json')\n            if not cold.get('complete') or not cold.get('fresh_process') or not cold.get('full_state_exact') or not cold.get('two_points_restored') or cold.get('optimizer_steps')!=0 or cold.get('scientific_decisions')!=0:\n                raise ValueError('Independent cold full recovery failed')")
s=replace(s,"'audit':report,'training_updates_executed':0,'model_selection_forbidden':True,'promotion_eligible':False}\n        elif mode=='journal_io_check':",
    "'audit':{'warm':report,'fresh':cold},'training_updates_executed':0,'model_selection_forbidden':True,'promotion_eligible':False}\n        elif mode=='journal_io_check':")
outputs[name]=s
name='ptcg_lab/framework_v2_scope.py';s=outputs[name]
s=replace(s,"    if receipt.get('candidate_manifest_sha256')!=spec.get('candidate_manifest_sha256'):",
    "    if type(spec.get('engineering_window_seconds')) is not int or spec['engineering_window_seconds']<=100 or receipt.get('engineering_window_seconds')!=spec['engineering_window_seconds']:\n        raise ValueError('Controller engineering measurement window changed')\n    if receipt.get('candidate_manifest_sha256')!=spec.get('candidate_manifest_sha256'):")
s=replace(s,"    return float(requested)\n", "    if requested>config['framework_v2_acceptance']['engineering_window_seconds']:raise ValueError('Requested window exceeds bound workload receipt')\n    return float(requested)\n")
outputs[name]=s
name='scripts/run_experiment.py';s=outputs[name]
s=replace(s,"'research/autonomy','research/environment','research/public_sources')",
    "'research/autonomy','research/environment','research/public_sources',\n                 'research/framework_optimization','research/proposals','experiments')")
outputs[name]=s
for name,s in outputs.items():
    compile(s,name,'exec');p=OUT/'route'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(s.encode('utf-8'))
original=read(V2/'baseline/manifest.json')
for name in outputs:
    current=ROOT/name
    if name in original['baseline']:assert sha(current)==original['baseline'][name]['sha256'],name
    else:assert not current.exists(),name
derived=copy.deepcopy(base)
derived.update(production_applied=False,server_job_started=False,
    derived_from_original_candidate_manifest_sha256=sha(V2/'reports/CANDIDATE_MANIFEST.json'),
    controller_differences=['Bound 2400-second engineering-only window at local and remote admission',
        'Independent cold process and canonical reference/pending validation',
        'Preserve and retrieve separate warm/cold results'])
derived['integration_targets']={n:sha(OUT/'route'/n) for n in outputs}
payload=OUT/'server_checkpoint_acceptance.py';compile(payload.read_bytes(),str(payload),'exec')
derived['source_files'][payload.relative_to(ROOT).as_posix()]=sha(payload)
(OUT/'CANDIDATE_MANIFEST.json').write_text(json.dumps(derived,indent=2)+'\n',encoding='utf-8')
config=read(V2/'reports/server-job-config.draft.json');config['check_wall_seconds']=2400
config['framework_v2_acceptance'].update(candidate_manifest_path=(OUT/'CANDIDATE_MANIFEST.json').relative_to(ROOT).as_posix(),
    candidate_manifest_sha256=sha(OUT/'CANDIDATE_MANIFEST.json'),engineering_window_seconds=2400,
    independent_cold_process_required=True)
(OUT/'checkpoint-config.json').write_text(json.dumps(config,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
diff=''
for name,s in outputs.items():
    before=(ROOT/name).read_text(encoding='utf-8') if (ROOT/name).exists() else ''
    diff+=''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
(OUT/'controller-route.diff').write_text(diff,encoding='utf-8')
print(json.dumps({'derived_targets':len(outputs),'window_seconds':2400,
    'independent_cold_process_required':True,'original_delivery_modified':False,
    'production_sources_modified':False,'manifest_sha256':sha(OUT/'CANDIDATE_MANIFEST.json')}))
