"""Bind final pre-activation limits and measure the unchanged bounded RPC frame."""
from pathlib import Path
import base64,json,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr14_acceptance_reuse import envelope,validate_local
D=ROOT/'research/autonomy/activations/TR14-volume-100000-20261031'
for n in ['SEGMENT_ACCEPTANCE_REUSE.json','configuration-template.json','phase-prepared.json']:
 p=D/n;b=D/'before-envelope-finalization'/n;b.parent.mkdir(parents=True,exist_ok=True);assert not b.exists();b.write_bytes(p.read_bytes())
doc=read_json(D/'SEGMENT_ACCEPTANCE_REUSE.json');doc['phase_runtime_sources']={k:sha256(ROOT/k) for k in doc['phase_runtime_sources']}
atomic_json(D/'SEGMENT_ACCEPTANCE_REUSE.json',doc)
def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
scope=envelope(doc,ref(D/'SEGMENT_ACCEPTANCE_REUSE.json'));validate_local(ROOT,scope)
cfg=read_json(D/'configuration-template.json');cfg['acceptance_reuse']=scope;atomic_json(D/'configuration-template.json',cfg)
phase=read_json(D/'phase-prepared.json');phase.update(acceptance_reuse=scope,remote_configuration_template=ref(D/'configuration-template.json'));atomic_json(D/'phase-prepared.json',phase)
files=trial_source_files(ROOT,ROOT,cfg);assert set(doc['phase_runtime_sources'])<=set(files)
payload={k:{'base64':base64.b64encode(v).decode(),'sha256':__import__('hashlib').sha256(v).hexdigest()} for k,v in files.items()}
size=len(json.dumps(payload).encode());assert size+150000<1024*1024
atomic_json(D/'REMOTE_BUNDLE_ACCEPTED.json',{'at':utcnow(),'complete':True,'source_payload_JSON_bytes':size,'reserved_manifest_and_RPC_bytes':150000,
 'unchanged_RPC_envelope_bytes':1024*1024,'all_required_phase_runtime_sources_included':True,'unaccepted_v3_candidate_not_packaged':True,
 'client_source_SHA256':sha256(ROOT/'ptcg_lab/server_trial.py')})
print({'source_payload_bytes':size,'reserved_manifest_RPC_bytes':150000,'fits_1MiB':True})
