"""Scope-only limits; preserve the global ledger and every sealed parent."""
import ast,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'accounting.py';s=p.read_text(encoding='utf-8');tree=ast.parse(s)
replacements={
'parent_hours':'''def parent_hours(state=None):
 from performance_legacy import sha
 ref=read(ROOT/'PARENT_REFERENCE.json')
 for name,digest in ref['parent_sources'].items():
  if sha(PROJECT/ref['parent_revision']/name)!=digest:raise ValueError('Historical A/qualification original changed')
 latest=ref['latest_closed_revision'];prior=PROJECT/latest['path']
 for name,digest in latest['sources'].items():
  if sha(prior/name)!=digest:raise ValueError('Sealed latest V9 proof/cost changed')
 old8=prior.parent/'v8_20261108_idle_GPU4';ref9=read(prior/'PARENT_REFERENCE.json')
 for name,digest in ref9['parent_sources'].items():
  if sha(old8/name)!=digest:raise ValueError('Sealed V8 originals or fees changed')
 ledger9=read(prior/'reports/FINAL_COST_LEDGER.json');ledger8=read(old8/'reports/FINAL_COST_LEDGER.json')
 if ledger9['parent_unchanged_hours']!=ledger8['cumulative_unaggregated_prior_and_v8_hours'] or ledger9['cumulative_unaggregated_prior_and_v9_hours']!=latest['cumulative_pending_hours']:raise ValueError('Prior costs cannot reset or double-count')
 # The unchanged V8 auditor validates its complete V4/V5/V6/V7 chain.
 import importlib.util
 spec=importlib.util.spec_from_file_location('_sealed_v8_accounting',old8/'accounting.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 if ledger8['parent_unchanged_hours']!=module.parent_hours():raise ValueError('Earlier parent aggregate differs')
 state=read(PROJECT/'research/autonomy/state.json') if state is None else state
 if state['budget_used']!=ref['scientific_budget_used_at_parent_seal']:raise ValueError('Original controller budget changed; reconcile first')
 return dict(latest['cumulative_pending_hours'])
''',
'availability':'''def global_availability():
 from ticket_scope import validate_authority
 from performance_legacy import sha
 authority=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json');validate_authority(authority,sha(ROOT/'AUTHORITY.json'))
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget'];totals,_=pending()
 if (policy['gpu_job_wall_hours_max'],policy['cpu_job_wall_hours_max'],policy['gpu_job_wall_hours_reserved_final'],policy['cpu_job_wall_hours_reserved_final'])!=(184,77,8,12):raise ValueError('Global policy changed; do not add the scoped increment twice')
 return {k:(184 if k=='GPU' else 78)-policy[k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-totals[k]/3600 for k in totals}

def scope_availability():
 totals,_=pending();base=parent_hours()
 return {k:maximum/3600-(totals[k]/3600-base[k]) for k,maximum in [('CPU',16200),('GPU',40800)]}

def availability(*,planning_api_version):
 if planning_api_version!=4:raise ValueError('Current bounded planning API required')
 global_remaining=global_availability();scoped=scope_availability()
 return {k:min(global_remaining[k],scoped[k]) for k in scoped}
'''}
lines=s.splitlines(keepends=True)
for node in sorted([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in replacements],key=lambda n:n.lineno,reverse=True):lines[node.lineno-1:node.end_lineno]=[replacements[node.name]]
s=''.join(lines).replace('cumulative_unaggregated_prior_and_v8_hours\':{k:v/3600','cumulative_unaggregated_prior_and_v10_hours\':{k:v/3600')
s=s.replace("'ordinary_hours_remaining':availability(planning_api_version=4)","'ordinary_hours_remaining':global_availability(),'scope_hours_remaining':scope_availability(),'new_round_caps_seconds':{'GPU':40800,'CPU':16200},'scoped_project_CPU_cap_hours':78,'original_global_CPU_cap_hours':77")
s=s.replace('every sealed V4/V5/V6/V7 fee once','every sealed V4/V5/V6/V7/V8/V9 fee once').replace('latest V7 cumulative','latest V9 cumulative').replace('add only V8 this_revision_hours','add only V10 this_revision_hours')
ast.parse(s);p.write_text(s,encoding='utf-8')
print('Scoped78CPU/4.5h and40800GPU seconds connected; global policy unchanged.')
