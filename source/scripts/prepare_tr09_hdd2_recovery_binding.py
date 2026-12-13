"""Prepare the original second TR09 binding without launching/registering a run."""
import copy,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,sha256,atomic_json,utcnow
from ptcg_lab.scientific_resume import validate_scope
from ptcg_lab.tr09_recovery_analysis import FIRST

p=Path(__file__).resolve().parents[1];s=read_json(p/'research/autonomy/state.json')
row=s['research_stage']['hypotheses']['TR09']
if row['status']!='started' or row['run_ids']!=[FIRST]:raise ValueError('Original second only, no new allowance')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
a_path=p/'runs/20261026T184809Z_hdd2-verified-recovery-report_5eac7a/verified-recovery-report.json'
a=read_json(a_path);point=a['source_point'];first=p/'runs'/FIRST
lease=read_json(first/'remote-job.json');raw=p/'runs'/a['archive_run_id']/'archive'
c=copy.deepcopy(read_json(first/'config.json'))
for k in ['post_retirement_forecast_bytes','matched_reference_path','matched_reference_sha256']:
 c.pop(k,None)
profile=read_json(p/'configs/hdd2-production-archive-route.json')['storage_profile']
proof={k:a[k] for k in ['source_progress_sha256','source_index_sha256','source_payload_config_sha256']}
proof['local_audit']=ev(a_path)
c.update(check_variant='derived_scientific',training_attempt_index=2,
 original_training_run_id=FIRST,prior_training_seconds=a['first_attempt_seconds'],
 server_project_root=profile['root'],storage_profile=profile,
 gpu_index=6,gpu_uuid='GPU-00000000-0000-0000-0000-12b9377cbe7e',
 gpu_preflight_evidence=ev(p/read_json(p/'research/autonomy/engineering/latest-gpu-probe-reference.json')['path']),
 source_league_sha256=a['source_league_sha256'],source_inflight=a['source_inflight'],
 existing_restore_source={'run_id':FIRST,'manifest_sha256':a['source_manifest_sha256'],
  'identity':lease['identity'],'lease_epoch':lease['lease_epoch'],
  'checkpoint_reference':point['checkpoint'],'cursor':point['cursor']},
 source_clean_checkpoint_recovery=proof,numeric_reference=a['numeric_reference'],
 terminal_cache_retirement=[],reserved_future_bytes=1024*2**20,
 parent_terminal_evidence=ev(first/'remote-terminal.json'))
if lease.get('journal_terminal_proof'):c['existing_restore_source']['journal_terminal_proof']=lease['journal_terminal_proof']
c['local_archive_sources']=[]
for ref in [point['checkpoint'],point['prefix'],*point['pending']]:
 path=raw/ref['path']
 if path.stat().st_size!=ref['bytes'] or sha256(path)!=ref['sha256']:raise ValueError('Original inherited archive bytes differ')
 c['local_archive_sources'].append({'path':path.relative_to(p).as_posix(),'sha256':ref['sha256'],'bytes':ref['bytes']})
validate_scope(p,c,time.time()+7199)
rejected=[]
for label,field,value in [('third_attempt','training_attempt_index',3),('spenttime_reset','prior_training_seconds',0),
 ('foreign_tail','additional_complete_tail',[{'path':'invented'}])]:
 bad=copy.deepcopy(c);bad[field]=value
 try:validate_scope(p,bad,time.time()+7199)
 except ValueError:rejected.append(label)
 else:raise AssertionError('Bad original recovery accepted: '+label)
cp=p/'configs/tr09-hdd2-original-second.proposed.json';atomic_json(cp,c)
out=p/'research/autonomy/engineering/hdd2-production-route-20261027/TR09-binding-check.json'
atomic_json(out,{'at':utcnow(),'status':'draft_full_original_scope_validated_not_registered_or_started',
 'config':ev(cp),'audit':ev(a_path),'original_controller_metrics_absent':not (first/'metrics.json').exists(),
 'original_attempts':read_json(first/'attempts.json'),'numeric_fixture':a['numeric_reference'],
 'checkpoint':point['checkpoint'],'pending_original_refs':len(point['pending']),
 'pending_decisions':a['pending_decisions'],'trained_decisions':a['trained_decisions'],
 'rejected_scope_violations':rejected,'no_new_scientific_raw_attempt_or_hypothesis':True,
 'before_training':'Need current HDD2 production archive actual acceptance, review + original preregistration binding, fresh authorized idle GPU and unchanged remaining budget.'})
print({'config':str(cp),'original_second_scope_validated':True,'negative_cases':rejected,
 'trained':a['trained_decisions'],'pending':a['pending_decisions'],'new_training_runs':0})
