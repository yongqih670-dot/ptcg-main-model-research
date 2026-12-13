"""Inactive prospective shared-GPU gates; never authorizes GPU work by itself."""
import hashlib,json,math
from pathlib import Path

GPU={'index':5,'uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e','name':'NVIDIA GeForce RTX 4090 D','driver':'615.71.09','total_MiB':49140}
LIMITS={'preflight_samples':300,'preflight_minimum_seconds':299,'minimum_free_GPU_MiB':20480,
        'maximum_owned_GPU_MiB':10240,'maximum_foreign_GPU_MiB':3072,
        'foreign_SM_median_percent_max':5,'foreign_SM_p95_percent_max':20,
        'foreign_memory_p95_percent_max':10,'foreign_SM_immediate_stop_percent':50,
        'foreign_SM_repeated_stop_percent':25,'foreign_SM_repeated_stop_samples':3,
        'maximum_observation_age_seconds':5,'minimum_full_case_trace_coverage':.99,
        'four_case_foreign_SM_median_range_max':2,'four_case_foreign_SM_p95_range_max':3,
        'four_case_foreign_memory_p95_range_max':3}

def canonical_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate_authorization(value,proposal_sha256):
    exact={'schema':1,'status':'DIRECT_USER_CONFIRMED','scope':'v7-GPU5-controlled-shared-B4-after-invalid-v6',
           'source_kind':'primary_user_reply','proposal_sha256':proposal_sha256,
           'new_B_cases':4,'whole_case_seconds':8100,'new_GPU_seconds_max':32400,
           'new_scientific_training':False,'all_old_results_originals_and_fees_retained':True}
    if not isinstance(value,dict) or any(type(value.get(k)) is not type(v) or value.get(k)!=v for k,v in exact.items()):
        raise PermissionError('Explicit primary-user confirmation of this exact shared proposal is required')
    if not isinstance(value.get('direct_user_reply'),str) or not value['direct_user_reply'].strip():
        raise PermissionError('Actual primary-user reply missing; delegated suggestions do not authorize shared execution')
    return True

def require_authorization(root):
    root=Path(root)
    path=root/'GPU_SHARED_AUTHORITY.json'
    if not path.exists():raise PermissionError('Shared GPU admission has not been approved; no GPU ticket or freeze')
    proposal=root/'GPU_SHARED_PROPOSAL.json'
    validate_authorization(json.loads(path.read_text(encoding='utf-8')),hashlib.sha256(proposal.read_bytes()).hexdigest())
    return json.loads(proposal.read_text(encoding='utf-8'))

def parse_pmon(line):
    if line.lstrip().startswith('#') or not line.strip():return None
    fields=line.split()
    if len(fields)<12 or fields[0]!=str(GPU['index']) or not fields[1].isdigit():
        raise ValueError('Unexpected physical GPU or unsupported pmon row')
    try:result={'pid':int(fields[1]),'SM':int(fields[3]),'memory':int(fields[4]),'framebuffer_MiB':int(fields[9])}
    except ValueError:raise ValueError('Required per-process metrics unsupported; never substitute zero')
    if not 0<=result['SM']<=100 or not 0<=result['memory']<=100 or result['framebuffer_MiB']<0:
        raise ValueError('Invalid per-process observation')
    return result

def statistics(values):
    values=sorted(values)
    if not values or any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in values):
        raise ValueError('Complete finite observations required')
    return {'minimum':values[0],'median':values[len(values)//2],
            'p95':values[min(len(values)-1,int(.95*len(values)))],'maximum':values[-1]}

def validate_preflight(observation):
    if observation.get('status')!='READ_ONLY_LOAD_OBSERVED' or observation['samples']<LIMITS['preflight_samples'] or observation['elapsed_seconds']<LIMITS['preflight_minimum_seconds']:
        raise ValueError('Full prospective300sample/299second external observation required')
    for label in ['device_before','device_after']:
        fields=[x.strip() for x in observation[label].split(',')]
        if fields[:5]!=[str(GPU['index']),GPU['uuid'],GPU['name'],GPU['driver'],str(GPU['total_MiB'])]:
            raise ValueError('Different physical GPU/model/driver')
        if int(fields[4])-int(fields[5])<LIMITS['minimum_free_GPU_MiB']:
            raise MemoryError('Shared initial GPU free reserve insufficient')
    if len(observation['identities'])!=1:raise ValueError('This proposal binds exactly one observed external process')
    if observation['sm_percent']['median']>LIMITS['foreign_SM_median_percent_max'] or observation['sm_percent']['p95']>LIMITS['foreign_SM_p95_percent_max'] or observation['sm_percent']['maximum']>25:
        raise ValueError('External SM load is outside proposed admission envelope')
    if observation['memory_percent']['p95']>10 or observation['framebuffer_MiB']['maximum']>3072:
        raise ValueError('External memory activity/footprint exceeds prospective limits')
    return observation['identities']

def validate_processes(rows,identities,allowed_external,owned_unit,gpu_free_MiB):
    """Compare fresh process birth identities, never merely PID/name equality."""
    own=0;foreign=0;seen=set()
    for row in rows:
        pid=str(row['pid']);identity=identities[pid]
        if owned_unit and owned_unit in identity.get('cgroup','').strip().split('/'):
            own+=row['framebuffer_MiB'];continue
        actual={k:identity[k] for k in ('uid','start_ticks')}
        if pid not in allowed_external or actual!=allowed_external[pid]:
            raise RuntimeError('Unrecognized external process or changed process birth')
        seen.add(pid);foreign+=row['framebuffer_MiB']
    if seen!=set(allowed_external):raise RuntimeError('Frozen external process set changed')
    if own>LIMITS['maximum_owned_GPU_MiB'] or foreign>LIMITS['maximum_foreign_GPU_MiB'] or gpu_free_MiB<LIMITS['minimum_free_GPU_MiB']:
        raise MemoryError('Shared physical or per-owner GPU envelope exceeded')
    return {'own_MiB':own,'foreign_MiB':foreign}

def validate_foreign_sample(sample,now,prior_high_samples=0):
    if not sample.get('supported',False) or not 0<=now-sample['observed_unix']<=5:
        raise RuntimeError('External-load monitor unsupported, stale or from the future')
    high=prior_high_samples+1 if sample['SM']>25 else 0
    if sample['SM']>50 or high>=3:raise RuntimeError('External load rose; stop only the owned engineering unit')
    return high

def performance_gate(summaries):
    if len(summaries)!=4:raise ValueError('Exactly all four B case traces required without selection')
    for s in summaries:
        if s['GPU']!=GPU or s['limits']!=LIMITS or s['external_identity']!=summaries[0]['external_identity']:
            raise ValueError('GPU, policy or external process identity changed across cases')
        if not s['complete'] or s['coverage']<.99 or s['maximum_gap_seconds']>5 or s['violations']:
            raise ValueError('Incomplete/violating shared trace invalidates whole frozen round')
        if s['foreign_SM']['median']>LIMITS['foreign_SM_median_percent_max'] or s['foreign_SM']['p95']>LIMITS['foreign_SM_p95_percent_max'] or s['foreign_memory']['p95']>10 or s['foreign_framebuffer_MiB_max']>3072:
            raise ValueError('Full-run external envelope exceeded')
    for field,key,bound in [('foreign_SM','median',2),('foreign_SM','p95',3),('foreign_memory','p95',3)]:
        values=[s[field][key] for s in summaries]
        if max(values)-min(values)>bound:raise ValueError('Cross-case external-load imbalance; no performance qualification')
    return True

def trace_metrics(rows,worker_began,worker_ended):
    """Unknown time is excluded from coverage and charged100% in upper statistics."""
    valid=[x for x in rows if x['supported']]
    if not valid or worker_began is None or worker_ended is None or worker_ended<=worker_began:
        return {'coverage':0.,'maximum_gap_seconds':float('inf'),'unknown_seconds':0.}
    gaps=[b['observed_unix']-a['observed_unix'] for a,b in zip(valid,valid[1:])]
    if any(x<0 for x in gaps):raise ValueError('Observation time regressed')
    unknown=0.
    for previous,current in zip(rows,rows[1:]):
        if current['observed_unix']<previous['observed_unix']:raise ValueError('Raw observation time regressed')
        if not current['supported']:
            unknown+=max(0,min(worker_ended,current['observed_unix'])-max(worker_began,previous['observed_unix']))
    covered=valid[0]['observed_unix']<=worker_began and valid[-1]['observed_unix']>=worker_ended
    return {'coverage':max(0,1-unknown/(worker_ended-worker_began)) if covered else 0.,
            'maximum_gap_seconds':max(gaps,default=0),'unknown_seconds':unknown,
            'unknown_samples':sum(not x['supported'] for x in rows),'fallback_samples':sum(bool(x.get('fallback')) for x in rows),
            'foreign_SM':statistics([x['SM'] if x['supported'] else 100 for x in rows]),
            'foreign_memory':statistics([x['memory'] if x['supported'] else 100 for x in rows]),
            'foreign_framebuffer_MiB_max':max(x['framebuffer_MiB'] for x in rows)}
