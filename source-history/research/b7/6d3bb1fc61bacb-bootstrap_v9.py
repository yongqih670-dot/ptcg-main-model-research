"""Create a CPU-only repair namespace from sealed originals; GPU stays locked."""
import ast, hashlib, json, pathlib, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
OLD=ROOT.parent/'v8_20261108_idle_GPU4'
began=time.monotonic()
sealed=json.loads((OLD/'FINAL_ACCEPTANCE.json').read_text(encoding='utf-8'))
assert sealed['status']=='INVALID_RESERVE_ADMISSION_ROUND_FULLY_ARCHIVED_NOT_QUALIFIED'
for path in OLD.rglob('*.py'):
    rel=path.relative_to(OLD)
    if any(x in rel.parts for x in ('reports','__pycache__')):continue
    target=ROOT/rel;target.parent.mkdir(exist_ok=True,parents=True)
    data=path.read_bytes()
    if len(rel.parts)==1:
        data=data.replace(b'framework-v8-',b'framework-v9-').replace(b'ptcg-framework-v8-',b'ptcg-framework-v9-')
        data=data.replace(b'PTCG_V8_READONLY_AUTHENTICATED_READY',b'PTCG_V9_READONLY_AUTHENTICATED_READY')
    target.write_bytes(data)
for name in ['INPUT_SOURCES.json','NATIVE_INPUTS.json','AUTHORITY.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json']:
    (ROOT/name).write_bytes((OLD/name).read_bytes())
(ROOT/'full_worker.py').write_bytes((OLD/'reports/inactive-archive-tail-repair/full_worker.py').read_bytes())
(ROOT/'reports/PATCH_REVIEW.json').write_bytes((OLD/'reports/inactive-archive-tail-repair/PATCH_REVIEW.json').read_bytes())
run=(ROOT/'run_job.py').read_text(encoding='utf-8')
run=run.replace(" if a.kind=='GPU':\n  from shared_gpu_policy", " if a.kind=='GPU':raise ValueError('No new GPU scope: inactive CPU-only repair')\n if a.kind=='GPU':\n  from shared_gpu_policy",1)
run=run.replace("a.worker!='archive_case_worker.py'", "a.worker not in ('archive_case_worker.py','archive_tail_worker.py')")
run=run.replace("old=ROOT/'reports'/('job-'+a.archive_case);source=read_job_report(old)", "old=(ROOT.parent/'v8_20261108_idle_GPU4' if a.worker=='archive_tail_worker.py' else ROOT)/'reports'/('job-'+a.archive_case);source=read_job_report(old)")
run=run.replace("if a.worker in ('transport_delta_worker.py'", "if a.worker in ('archive_tail_worker.py','transport_delta_worker.py'")
run=run.replace("'authority':'2026-11-07 direct user: complete full framework optimization for subsequent formal activation; isolated engineering, no science/controller transfer.'", "'authority':'Direct complete-framework instruction: bounded CPU-only zero-update recovery/archive-tail repair acceptance; fresh GPU scope absent; science zero.'")
(ROOT/'run_job.py').write_text(run,encoding='utf-8')
remote=(ROOT/'remote_job.py').read_text(encoding='utf-8')
remote=remote.replace("if P['kind'] not in ('CPU','GPU')", "if P['kind']!='CPU':raise ValueError('CPU-only inactive repair; GPU has no forward authority')\nif P['kind'] not in ('CPU','GPU')",1)
remote=remote.replace("P['worker'] not in ('transport_delta_worker.py'", "P['worker'] not in ('archive_tail_worker.py','transport_delta_worker.py'")
(ROOT/'remote_job.py').write_text(remote,encoding='utf-8')
# Parent retention proof supplies only real, already reconstructed original bytes.
idx=(ROOT/'archive_index.py').read_text(encoding='utf-8')
idx=idx.replace(' result={}\n', ''' result={}
 prior=ROOT.parent/'v8_20261108_idle_GPU4'
 for digest,proof in json.loads((prior/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json').read_text(encoding='utf-8')).items():
  if proof['kind']=='original_full_hash_ACK':result[digest]={'archive_root':Path(proof['source']),'ack':proof['ACK']}
  elif proof['kind']=='exact_retained_original_file':result[digest]=Path(proof['source'])
  else:raise ValueError('Unknown sealed original proof')
''',1)
(ROOT/'archive_index.py').write_text(idx,encoding='utf-8')
# Report helper only. No freeze/admission interface exists in this CPU namespace.
(ROOT/'performance.py').write_text('''from pathlib import Path
from performance_legacy import read,sha,save_new,read_job_report
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[4]
''',encoding='utf-8')
bindings={n:hashlib.sha256((OLD/n).read_bytes()).hexdigest() for n in ['FINAL_ACCEPTANCE.json','reports/FINAL_COST_LEDGER.json','reports/FINAL_ARCHIVE.json','PERFORMANCE_PROTOCOL.json']}
ref={'parent_revision':OLD.name,'parent_sources':bindings,'parent_pending_hours':sealed['cumulative_pending_hours'],'scientific_budget_used':json.loads((ROOT.parents[4]/'research/autonomy/state.json').read_text(encoding='utf-8-sig'))['budget_used'],'GPU_scope_authorized':False}
(ROOT/'PARENT_REFERENCE.json').write_text(json.dumps(ref,indent=2),encoding='utf-8')
for path in ROOT.rglob('*.py'):
    if 'reports' not in path.relative_to(ROOT).parts:ast.parse(path.read_bytes())
receipt={'status':'INACTIVE_CPU_ONLY_REPAIR_PREPARED','GPU_authority':False,'science_credit':0,'parent_source_bindings':bindings}
(ROOT/'reports/BOOTSTRAP.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
(ROOT/'reports/preparation-bootstrap.json').write_text(json.dumps({'aggregation_id':'framework-v9-bootstrap','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},indent=2),encoding='utf-8')
print(json.dumps(receipt))
