"""Recover the first CPU-tested manifest from its immutable run source snapshot."""
import sys,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_server import trial_source_files
from ptcg_lab.tr17_scope import AUTH
from ptcg_lab.tr17_framework import SWITCHES
run=root/'runs/20261104T122038Z_tr17-cpu-runtime-002_2d9668';base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
files=trial_source_files(run/'source',root,{'forward_phase':'TR17','check_variant':'tr17_native'})
body={'schema':1,'authority':AUTH,'optimizations':SWITCHES,'stage':'TR17',
 'runtime_sources':{k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
 'teacher_commit':'94147fb4b1f2779fdba2fb31220d14d01f023c86','status':'engineering_candidate_not_scientific_acceptance'}
testpath=base/'CPU-002-runtime-reconstructed.json';atomic_json(testpath,body)
expected=read_json(run/'metrics.json')['runtime_manifest']
if sha256(testpath)!=expected['sha256']:raise ValueError('Source snapshot does not reconstruct exact tested manifest')
(root/expected['path']).write_bytes(testpath.read_bytes())
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
phase['CPU_runtime_acceptance']={'path':(run/'TR17-CPU-RUNTIME-ACCEPTED.json').relative_to(root).as_posix(),'sha256':sha256(run/'TR17-CPU-RUNTIME-ACCEPTED.json')}
atomic_json(root/'research/autonomy/state.json',state)
atomic_json(base/'RUNTIME_MANIFEST_IMMUTABLE_RECONCILIATION.json',{'at':utcnow(),'complete':True,
 'CPU_002_original_binding_restored_byte_exact':expected,'reconstructed_from_original_immutable_source_snapshot':True,
 'future_candidates_use_content_named_immutable_paths':True,'old_run_receipt_not_modified':True,
 'candidate_changes_since_CPU_002_require_targeted_difference_checks_and_actual_GPU_checks':True})
print({'restored_original_runtime_sha256':sha256(root/expected['path']),'sources':len(files)})
