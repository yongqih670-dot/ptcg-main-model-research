"""Prepare an allowlisted public result update; never reads model/state payloads."""
from pathlib import Path
import copy,hashlib,json,re,subprocess,sys,time
from collections import Counter
sys.stdout.reconfigure(encoding='utf-8')
BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[1]
DEST=BASE/'curated-repository'
EXPECTED='5863b20ce443a6b9e57de36d4ceb7063c36f6c13'
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(['git','-c','safe.directory='+str(DEST).replace('\\','/'),'-C',str(DEST),*args],text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD')==EXPECTED
previous_preparation=BASE/'tr12-publication-prepared.local.json'
if previous_preparation.exists():
    previous=read(previous_preparation)
    assert previous['expected_parent']==EXPECTED
    for row in previous['files']:
        assert digest(DEST/row['path'])==row['sha256'], 'Inspect edits since preparation: '+row['path']
    actual=set(git('diff','--name-only').splitlines())|set(git('ls-files','--others','--exclude-standard').splitlines())
    assert actual==set(previous['changed_paths']), 'Inspect additional publication edits'
else:
    assert not git('status','--porcelain'), 'Preserve and inspect any preexisting publication edits'
assert (BASE/'FULL_DATA_UPLOAD_CANCELLED.json').exists()
state=read(ROOT/'research/autonomy/state.json')
assert state['status']=='stopped_by_user' and state['active_job'] is None
phase=state['forward_phases']['TR12'];assert phase['no_further_training']
result=read(ROOT/'research/autonomy/TR12-result.json')
assert result['completed_independent_BO3']==5650 and not result['original_training_target_complete'] and not result['promotion_eligible']
sources={};mapping={};changed=set()
backup=BASE/'tr12-sync-before';backup.mkdir(exist_ok=previous_preparation.exists())
original_tracked=git('ls-files').splitlines()
for name in ['README.md','docs/RESULTS.md','docs/REPRODUCE.md','docs/DATA.md','research/autonomy/CURRENT_VOLUME.json','manifests/publication-scope.json','manifests/curated-files.json']:
    p=backup/name
    if not previous_preparation.exists():
        p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((DEST/name).read_bytes())
    else:
        assert p.is_file(), 'Missing original publication backup'
private_preserved={p:digest(ROOT/p) for p in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
    'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json','research/autonomy/TR12-final-summary.txt','research/autonomy/TR12-result.json']}
def write(name,content):
    p=DEST/name;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes((content if isinstance(content,bytes) else content.encode('utf-8')))
    changed.add(name)
def source(name):
    p=ROOT/name;sources[name]={'source_sha256':digest(p),'source_bytes':p.stat().st_size};return read(p)
def rewrite(value):
    if isinstance(value,dict):
        if 'path' in value and 'sha256' in value:
            old=value['path'];public=mapping.get(old,old)
            if (DEST/public).is_file():
                return {'path':public,'sha256':digest(DEST/public),'original_source_sha256':value['sha256']}
            return {'private_source_sha256':value['sha256'],'published_payload':False}
        return {k:rewrite(v) for k,v in value.items()}
    if isinstance(value,list):return [rewrite(v) for v in value]
    if isinstance(value,str):
        value=re.sub(r'(?<![A-Za-z])[A-Za-z]:[\\/](?:[^\s"\n]+[\\/])*[^\s"\n]*','<private-local-path>',value)
        value=re.sub(r'/mnt/(?:STORAGE1|STORAGE2)/[^\s"\n]*','<private-server-path>',value)
        return value
    return value
def put_json(name,value,source_name=None):
    write(name,json.dumps(rewrite(value),ensure_ascii=False,indent=2)+'\n')
    if source_name:
        mapping[source_name]=name;sources[source_name].setdefault('public_files',[]).append(name)
def publish_projection(src,keys=None,name=None):
    obj=source(src)
    if keys:obj={k:obj[k] for k in keys}
    put_json(name or src,obj,src)

# Only public result rows, never observations/actions/replays/training trajectories.
pipeline=read(ROOT/'research/autonomy/engineering/TR12-early-stop-evaluation-pipeline.json')
assert pipeline['status']=='complete'
evaluation={}
for role,count in [('smoke',50),('primary',3200),('development',2400)]:
    rid=pipeline['runs'][role];prefix=f'runs/{rid}'
    config=source(prefix+'/config.json');metrics=source(prefix+'/metrics.json')
    assert metrics['complete'] and metrics['series_count']==count
    assert all(metrics[k]==0 for k in ['errors','invalid_actions','timeouts','internal_random_fallbacks'])
    keep=['job_kind','hypothesis_id','workers','save_all_replays','stop_on_internal_fallback','bootstrap_samples',
          'native_environment_seed_not_exposed','no_posthoc_extension','endpoint_selection','evaluation_stage',
          'series_count','policy_seed','bootstrap_seed','opponent_manifest','matchups','learning_gate',
          'balanced_seats_per_arm','balanced_seats_per_cell','weights','reported_contrasts',
          'original_four_subpanel_also_reported','secondary_claims_descriptive_without_multiplicity_adjustment',
          'promotion_requires_all_existing_independent_gates','training_run_id']
    public_config={k:config[k] for k in keep if k in config}
    public_config.update(reference_only=True,execution_authorized=False,source_config_sha256=sources[prefix+'/config.json']['source_sha256'])
    cfgname=f'configs/TR12/early-stop-{role}.json'
    put_json(cfgname,public_config,prefix+'/config.json')
    put_json(f'evidence/runs/{rid}/metrics.json',metrics,prefix+'/metrics.json')
    raw=ROOT/prefix/'series.jsonl';sources[prefix+'/series.jsonl']={'source_sha256':digest(raw),'source_bytes':raw.stat().st_size}
    records=[json.loads(line) for line in raw.read_text(encoding='utf-8').splitlines() if line.strip()]
    assert len(records)==count and {r['series_id'] for r in records}==set(range(count))
    compact=[]
    for row in sorted(records,key=lambda r:r['series_id']):
        assert row['statuses']==['DONE','DONE'] and row['result'] in ['win','draw','loss']
        assert row['policy_invalid_count']==0 and row.get('internal_random_fallback_count',0)==0 and not row.get('error')
        compact.append({k:row[k] for k in ['series_id','cell_id','candidate_seat','result','statuses','policy_invalid_count','internal_random_fallback_count']})
    dest=f'evidence/TR12/{role}-outcomes.jsonl'
    write(dest,''.join(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n' for row in compact))
    mapping[prefix+'/series.jsonl']=dest;sources[prefix+'/series.jsonl']['public_files']=[dest]
    evaluation[role]={'run_id':rid,'series_count':count,'config':cfgname,'outcomes':dest,'metrics':f'evidence/runs/{rid}/metrics.json'}

publish_projection('agents/learned/tr12-early-stop-v15/spec.json')
publish_projection('research/autonomy/TR12-training-outcomes-descriptive.json')
cadence_keys=['at','source_run_id','gaps','configured_trigger_seconds','maximum_file_mtime_gap_seconds','file_mtime_gaps_over600',
    'strict600_second_durable_publication_compliance_certified','evidence_limit','source_code_mechanism',
    'current_two_point_byte_recovery_passed','full_unattended_route_certified','training_restarted_or_changed']
publish_projection('research/autonomy/TR12-checkpoint-cadence-audit.json',cadence_keys)
cost=source('research/autonomy/TR12-final-cost-reconciliation.json')
put_json('research/autonomy/TR12-final-cost-reconciliation.json',cost,'research/autonomy/TR12-final-cost-reconciliation.json')
recovery=source('research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json')
gpu_metrics=source(recovery['GPU_zero_update_acceptance']['path'])
g=gpu_metrics['derived_GPU_restore']
recovery_public={k:v for k,v in recovery.items() if k not in ['CPU_recovery','GPU_zero_update_acceptance','GPU_terminal']}
recovery_public.update(source_outbox_ACKs_verified=477,model_tensors=g['model_tensors'],optimizer_states=g['optimizer_states'],
    GPU_numeric_checks={k:g[k] for k in ['conditional_logp_checks','conditional_logp_max_error','conditional_logp_tolerance',
        'CPU_GPU_value_max_error','CPU_GPU_value_tolerance','same_GPU_fresh_process_rng_and_outputs_exact','sampling_rng_restored_after_probe']},
    publication_scope='Selected recovery verification summary only. No checkpoint/optimizer/RNG/league/cursor/pending payloads are published.')
put_json('research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json',recovery_public,
    'research/autonomy/engineering/TR12-early-stop-full-recovery-accepted.json')
protocol=source('research/autonomy/TR12_EARLY_STOP_PROTOCOL.json')
point=protocol['last_committed_endpoint']['source_point']
public_protocol={k:v for k,v in protocol.items() if k not in ['authority','last_committed_endpoint']}
public_protocol['last_committed_endpoint']={'source_run_id':protocol['last_committed_endpoint']['source_run_id'],
    'version':point['cursor']['version'],'actual_unique_lineage':106935,'checkpoint_sha256':point['checkpoint']['sha256'],
    'model_sha256':read(ROOT/'agents/learned/tr12-early-stop-v15/spec.json')['model_sha256'],
    'unoptimized_pending_decisions':6807,'recovery_reference_list_published':False}
put_json('research/autonomy/TR12_EARLY_STOP_PROTOCOL.json',public_protocol,'research/autonomy/TR12_EARLY_STOP_PROTOCOL.json')
stop=source('research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json')
put_json('research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json',{k:stop[k] for k in ['at','training_stopped_by_user',
    'scientific_training_and_retries_forbidden','source_run_id','endpoint_selection','original_volume_goal_complete',
    'full_dataset_GitHub_upload_remains_cancelled','preserve_all_originals_and_recovery_references']},'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json')
process=source('research/autonomy/TR12-process-analysis.json')
process['original_pre_evaluation_interpretation']=process['independent_strength_conclusion']
process['independent_strength_conclusion']='Final frozen evaluation is complete and inconclusive; see TR12-result.json. The original process-analysis snapshot preceded evaluation.'
put_json('research/autonomy/TR12-process-analysis.json',process,'research/autonomy/TR12-process-analysis.json')
panel_src=read(ROOT/'research/autonomy/TR12-result.json')['panel']['path']
publish_projection(panel_src,name='evidence/TR12/panel-analysis.json')
final=copy.deepcopy(source('research/autonomy/TR12-result.json'))
final['publication_note']='Selected report; unavailable local evidence references are represented by source hashes, not downloadable recovery archives.'
put_json('research/autonomy/TR12-result.json',final,'research/autonomy/TR12-result.json')
publish_projection('research/autonomy/CURRENT_VOLUME.json')

# Documentation and an offline statistics verifier are supplied as reviewed files.
for name in ['README.md','docs/TR12_FINAL_REPORT.md','docs/RESULTS.md','docs/REPRODUCE.md','docs/DATA.md','tools/verify_tr12_results.py']:
    prepared=BASE/'tr12-docs-prepared'/name
    assert prepared.is_file(),name
    write(name,prepared.read_bytes())

scope=read(backup/'manifests/publication-scope.json')
scope.update(base_code_snapshot_cutoff_utc=scope['science_snapshot_cutoff_utc'],science_snapshot_cutoff_utc=result['at'],
    TR12_final_evaluation_published=True,TR12_training_stopped_by_user=True,TR12_original_volume_goal_complete=False,
    compact_evaluation_outcomes_published=5650,raw_training_or_replay_payloads_published=False,
    recovery_payloads_published=False,source_code_snapshot_updated=False,
    latest_result_report='docs/TR12_FINAL_REPORT.md',statistics_verifier='tools/verify_tr12_results.py')
put_json('manifests/publication-scope.json',scope)
put_json('manifests/tr12-final-publication.json',{'schema':1,'published_at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
    'scope':'Selected TR12 final reports, frozen evaluation configurations, compact BO3 outcomes and statistical verification only',
    'source_evidence':sources,'evaluation':evaluation,'original_scientific_sources_modified':False,
    'sanitization':'Absolute private paths and runtime details are excluded; full recovery reference lists and payloads are not published. Source SHA256 and public-file SHA256 are distinct.',
    'training_stopped_by_user':True,'original_training_target_complete':False,'full_data_upload_cancelled':True,
    'original_local_and_server_recovery_data_retained':True,'no_new_training_evaluation_or_optimization':True})
paths=set(original_tracked)|changed
paths.discard('manifests/curated-files.json')
rows=[{'path':name,'bytes':(DEST/name).stat().st_size,'sha256':digest(DEST/name)} for name in sorted(paths)]
write('manifests/curated-files.json',json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
assert all(digest(ROOT/p)==h for p,h in private_preserved.items()),'Original state/reports changed'
private_patterns=[r'(?i)(?:ghp_|github_pat_)[a-z0-9_]{12,}',r'-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----',
    r'\b115\.190\.138\.171\b',r'(?i)[a-z]:[\\/](?:users|pokemon)',r'/mnt/HDD[12]_3TB/project_user']
for name in changed:
    p=DEST/name;assert p.suffix not in {'.pt','.pth','.gz','.tar','.zip','.7z','.bin','.blob'}
    data=p.read_bytes();text=data.decode('utf-8');assert len(data)<2**20,name
    assert 'http<private' not in text,name
    assert not any(re.search(pattern,text) for pattern in private_patterns),name
    if p.suffix=='.json':
        def guard(x):
            if isinstance(x,dict):
                assert not any(k in {'optimizer','rng','cpu_sampler_rng','archive_state','live_expected','checkpoint_objects','pending'} and isinstance(v,(dict,list)) for k,v in x.items()),name
                for v in x.values():guard(v)
            elif isinstance(x,list):
                for v in x:guard(v)
        guard(json.loads(text))
payload={'repository_full_name':'yongqih670-dot/ptcg-main-model-research','expected_parent':EXPECTED,
    'base_tree_sha':git('rev-parse','HEAD^{tree}'),'changed_paths':sorted(changed),'deleted_paths':[],
    'source_preservation':private_preserved,'public_file_count':len(rows)+1,
    'publication_bytes':sum((DEST/p).stat().st_size for p in changed),
    'files':[{'path':name,'bytes':(DEST/name).stat().st_size,'sha256':digest(DEST/name),
        'git_blob_sha':hashlib.sha1(b'blob '+str((DEST/name).stat().st_size).encode()+b'\0'+(DEST/name).read_bytes()).hexdigest()} for name in sorted(changed)]}
(BASE/'tr12-publication-prepared.local.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in payload.items() if k not in ['files','source_preservation']},ensure_ascii=False,indent=2))
