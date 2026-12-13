"""Finish exact scoped resource gates before the real CPU difference cut."""
import ast,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'capacity_scope_worker.py';text=p.read_text(encoding='utf-8')
forecast=json.loads((ROOT/'reports/reused/V9_PLANNING_CENSUS.json').read_text(encoding='utf-8'))['complete_B4_growth_upper_bound_bytes']
assert text.count('__FORECAST_BYTES__')==1;text=text.replace('__FORECAST_BYTES__',str(forecast));ast.parse(text);p.write_text(text,encoding='utf-8')
p=ROOT/'admission.py';text=p.read_text(encoding='utf-8')
old="growth=math.ceil((read(ROOT/'APPROVED_SCOPE_DRAFT.json')['current_projected_server_GiB']*2**30-read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['server']['total_logical_bytes']-2**30)*remaining/4)+2**30"
new="growth=math.ceil((read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['complete_B4_growth_upper_bound_bytes']-2**30)*remaining/4)+2**30"
assert old in text;text=text.replace(old,new);p.write_text(text,encoding='utf-8')
p=ROOT/'remote_job.py';text=p.read_text(encoding='utf-8')
anchor="case=root/'engineering'/P['case'];case.mkdir(mode=0o700)"
assert anchor in text
role="""if P['kind']=='CPU' and not (P['CPU_cores']==1 and not P['arguments'] and (P['worker']=='archive_case_worker.py' and P['interactive_archive'] and P.get('archive_reuse') and 0<P['maximum_seconds']<=1800 or P['worker']=='capacity_scope_worker.py' and not P['interactive_archive'] and P['maximum_seconds']==300)):
 raise ValueError('Only exact CPU original archive or bounded capacity acceptance role is authorized')
"""
text=text.replace(anchor,role+anchor);ast.parse(text);p.write_text(text,encoding='utf-8')
print({'forecast_bytes':forecast,'CPU_role_hardened':True,'large_allocation':False})
