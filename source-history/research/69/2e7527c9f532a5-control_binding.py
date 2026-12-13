"""Require the exact CPU-accepted control-only delta before a GPU ticket."""
import hashlib,json
from pathlib import Path
def verify(root):
    root=Path(root)
    def read(p):return json.loads(p.read_text(encoding='utf-8'))
    def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
    forward=root/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json'
    wire=root/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v3.json'
    accounting=root/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v4.json'
    path=accounting if accounting.exists() else wire if wire.exists() else forward if forward.exists() else root/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json'
    if not path.exists():raise RuntimeError('Real CPU/source difference acceptance required before GPU registration')
    proof=read(path)
    if proof.get('status')!='PASS' or not proof.get('all_numerical_native_PPO_functions_unchanged'):
        raise ValueError('Control-only source proof incomplete')
    for name,digest in proof['accepted_control_source_sha256'].items():
        if sha(root/name)!=digest:raise ValueError('CPU-accepted control source changed: '+name)
    for name,digest in proof['actual_CPU_evidence_sha256'].items():
        if sha(root/name)!=digest:raise ValueError('Actual CPU acceptance evidence changed')
    return {**proof,'certificate_file':path.relative_to(root).as_posix()}
