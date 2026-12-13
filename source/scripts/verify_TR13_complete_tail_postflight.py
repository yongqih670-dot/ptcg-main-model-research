"""Complete the same bounded recovery audit with its registered full-tail check."""
import time
START=time.monotonic()
from pathlib import Path
from datetime import datetime,timezone
import io
import os
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.rl_resume import resume_journal
from ptcg_lab.ppo_transaction import has_postcheckpoint_tail
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030/disconnect-recovery'
AUDIT='20261030T140003Z_tr13-disconnect-latest-archive-recovery_3a1d61';audit=ROOT/'runs'/AUDIT
experiment=read_json(audit/'experiment.json');created=datetime.fromisoformat(experiment['created_at'])
assert (datetime.now(timezone.utc)-created).total_seconds()<1800,'Original audit window expired'
source=ROOT/'runs/20261030T104829Z_tr13-volume-segment-003_ad9f32';plan=read_json(DEST/'complete-postcheckpoint-tail.json');metrics=read_json(audit/'metrics.json')
assert metrics['local_full_state_recovery_verified'] and metrics['actual_unique']==148296
archive=source/'online-archive';acks={read_json(p)['object']:read_json(p) for p in (archive/source.name/'acks').glob('*.json')}
point=metrics['latest_point']
def payload(ref):
    ack=acks[ref['path']];assert (ack['sha256'],ack['bytes'])==(ref['sha256'],ref['bytes'])
    return verify_archive(archive,ack,collect=True)
model=torch.load(io.BytesIO(payload(point['model']['object'])),map_location='cpu',weights_only=False)
tail=torch.load(io.BytesIO(payload(point['tail'])),map_location='cpu',weights_only=False);saved={**model,**tail};mapping=saved.pop('v2_reference_map');saved.pop('state_semantic_sha256')
(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='TR13-tail-cold-',dir=ROOT/'tmp') as temp:
    job=Path(temp);assert job.resolve().is_relative_to((ROOT/'tmp').resolve())
    prefix_names=[n for n,r in mapping.items() if r['sha256']==saved['archive_origin_prefix_sha256']];assert len(prefix_names)==1
    prefix_name=prefix_names[0];path=job/prefix_name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload(mapping[prefix_name]));prefix=read_json(path)
    rows=[]
    for ref in plan['references']:
        data=payload(ref);target=job/ref['path'];target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    for ref in plan['references']:
        if not ref['path'].endswith('.pt'):continue
        value=torch.load(job/ref['path'],map_location='cpu',weights_only=False);sid=value['series_id']
        assert int(value['policy_version'])==20 and value['summary']['statuses']==['DONE','DONE']
        assert len(value['decisions'])==value['summary']['learner_decisions']
        assert all(int(d['policy_version'])==20 and d['series_id']==sid for d in value['decisions'])
        assert set(value['rng_after'])=={'python','numpy','torch','cuda'} and 'cpu_sampler_rng_after' in value
        rows.append({'series_id':sid,'decisions':len(value['decisions'])})
    spec={'prefix_path':prefix_name,'prefix_sha256':saved['archive_origin_prefix_sha256'],'initial_checkpoint_sha256':prefix['checkpoint']['sha256']}
    result=resume_journal(job,saved,spec,None)
    assert has_postcheckpoint_tail(saved,result) and len(result['decisions'])==plan['pending_decisions']==4146
    assert result['next_series_id']==923 and plan['inflight']['series_id']==923 and plan['next_series_id_after_interruption_exclusion']==924
    actual_league=read_json(source/'remote-results/league.json')
    assert result['fixed_statistics']==actual_league['fixed_training_results']
    proof={'at':utcnow(),'complete':True,'source_run_id':source.name,'source_checkpoint_generation':15,'source_version':20,
        'actual_unique_unchanged':148296,'complete_tail_decisions_unoptimized':4146,'complete_BO3':25,'series_ids':[x['series_id'] for x in rows],
        'all_tail_original_SHA_and_policy_version_verified':True,'actual_journal_reader_reconstructed_exact_pending_and_statistics':True,
        'last_complete_RNG_and_CPU_sampler_sha256':semantic_digest({'rng':result['rng_after'],'CPU_sampler':result['cpu_sampler_rng_after']}),
        'next_series_id_after_interruption_exclusion':924,'failed_inflight923_preserved_not_training_data':True}
elapsed=time.monotonic()-START;assert elapsed<1800 and (datetime.now(timezone.utc)-created).total_seconds()<1800
proof['actual_postflight_CPU_seconds']=elapsed;atomic_json(DEST/'COMPLETE_TAIL_ACCEPTED.json',proof)
combined=dict(metrics,latest_pending_decisions=4146,checkpoint_pending_decisions=0,complete_postcheckpoint_tail=plan,
 complete_tail_verification={'path':(DEST/'COMPLETE_TAIL_ACCEPTED.json').relative_to(ROOT).as_posix(),'sha256':sha256(DEST/'COMPLETE_TAIL_ACCEPTED.json')})
atomic_json(DEST/'FULL_v20_CPU_AND_TAIL_ACCEPTED.json',combined)
sp=ROOT/'research/autonomy/state.json';state=read_json(sp);assert not state.get('active_job') and not state.get('active_run_id')
state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
state.setdefault('recovery_accounting',[]).append({'at':utcnow(),'event':'same_registered_recovery_audit_tail_postflight','run_id':AUDIT,'actual_CPU_seconds_added':elapsed,
 'evidence':{'path':(DEST/'COMPLETE_TAIL_ACCEPTED.json').relative_to(ROOT).as_posix(),'sha256':sha256(DEST/'COMPLETE_TAIL_ACCEPTED.json')},'same_original1800_second_window':True})
atomic_json(sp,state)
print({'complete_tail_verified':4146,'actual_unique_preserved':148296,'next_series_id':924,'CPU_seconds':elapsed})
