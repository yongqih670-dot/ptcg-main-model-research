"""Once-only sealed V8 parent plus actual CPU-only repair expenses."""
import datetime, hashlib, json, math
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[4]
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def parent_hours(state=None):
    ref=read(ROOT/'PARENT_REFERENCE.json');old=ROOT.parent/ref['parent_revision']
    for name,digest in ref['parent_sources'].items():
        if sha(old/name)!=digest:raise ValueError('Sealed V8 parent changed')
    state=read(PROJECT/'research/autonomy/state.json') if state is None else state
    if state['budget_used']!=ref['scientific_budget_used']:raise ValueError('Global accounting changed: reconcile before work')
    return dict(ref['parent_pending_hours'])
def pending():
    totals={k:v*3600 for k,v in parent_hours().items()};rows=[]
    for p in sorted((ROOT/'reports').glob('preparation-*.json'))+sorted((ROOT/'reports').glob('job-*/receipt.json'))+sorted((ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json')):
        x=read(p);s=x['charged_seconds'];k=x['kind']
        if k not in totals or not math.isfinite(s) or s<0:raise ValueError('Invalid fee')
        totals[k]+=s;rows.append({'aggregation_id':x['aggregation_id'],'kind':k,'seconds':s,'receipt':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
    if len(rows)!=len({x['aggregation_id'] for x in rows}):raise ValueError('Duplicate fee ID')
    return totals,rows
def availability(*,planning_api_version):
    if planning_api_version!=4:raise ValueError('Bounded planning API required')
    totals,_=pending();state=read(PROJECT/'research/autonomy/state.json');budget=read(PROJECT/'research/autonomy/policy.json')['budget']
    return {k:budget[k.lower()+'_job_wall_hours_max']-budget[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-v/3600 for k,v in totals.items()}
def snapshot(seal=False):
    if seal and (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Active work remains')
    totals,rows=pending();parent=parent_hours()
    row={'aggregation_id':'framework-v9-CPU-only-archive-tail-repair','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' if seal else 'IN_PROGRESS_SNAPSHOT',
         'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'parent_unchanged_hours':parent,
         'this_revision_hours':{k:v/3600-parent[k] for k,v in totals.items()},
         'cumulative_unaggregated_prior_and_v9_hours':{k:v/3600 for k,v in totals.items()},
         'ordinary_hours_remaining':availability(planning_api_version=4),'components':rows,
         'parent_reference_sha256':sha(ROOT/'PARENT_REFERENCE.json'),'science_credit':0,'global_ledger_modified':False,
         'final_reserves_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'all_old_fees_retained_once':True}
    p=ROOT/'reports'/('FINAL_COST_LEDGER.json' if seal else 'CURRENT_COST_LEDGER.json')
    with p.open('x' if seal else 'w',encoding='utf-8') as f:json.dump(row,f,indent=2)
    return row
