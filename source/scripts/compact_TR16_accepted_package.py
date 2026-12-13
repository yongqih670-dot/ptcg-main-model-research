"""Drop only unreachable legacy workers, then import the exact package in isolation."""
from pathlib import Path
import copy,hashlib,json,subprocess,sys,shutil
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,validate_local
D=e.DEST/'confirmed-revision-20261103'
s=e.idle_state();p=s['forward_phases']['TR16'];cfg=read_json(R/p['remote_configuration_template']['path']);basis=p['acceptance_reuse']
files=trial_source_files(R,R,cfg);sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
prior=basis['document']['phase_runtime_sources'];removed=sorted(set(prior)-set(sources))
assert removed==['ptcg_lab/continuous_mainline.py','ptcg_lab/scientific_resume.py']
assert not set(sources)-set(prior) and all(v==prior[n] for n,v in sources.items())
assert scientific_sources(R)==basis['document']['scientific_sources']
work=R/'tmp/TR16-wire-import';assert not work.exists();work.mkdir(parents=True)
for name,raw in files.items():
 path=work/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
code="import sys;from pathlib import Path;import ptcg_lab.server_trial_worker,ptcg_lab.server_trial_agent,ptcg_lab.tr16_train,ptcg_lab.tr16_prepare,ptcg_lab.tr16_transport;assert Path(ptcg_lab.server_trial_worker.__file__).resolve().is_relative_to(Path.cwd());assert not (Path.cwd()/'ptcg_lab/scientific_resume.py').exists();assert not (Path.cwd()/'ptcg_lab/continuous_mainline.py').exists();print('isolated_TR16_imports_passed')"
x=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-B','-c',code],cwd=work,capture_output=True,text=True,timeout=40)
if x.returncode:raise RuntimeError(x.stderr[-2000:])
review={'at':utcnow(),'complete':True,'removed_unreachable_legacy_workers':removed,'all_retained_source_bytes_unchanged':True,
 'scientific_core_bytes_unchanged':True,'exact_package_isolated_import_passed':True,'no_new_service_GPU_science_or_attempt':True,
 'CPU_transport_proof_reused':p['transport_acceptance'],'unchanged_control_frame_limit_bytes':2**20}
atomic_json(D/'PACKAGE_DIFFERENCE_ACCEPTED.json',review)
native=copy.deepcopy(read_json(R/cfg['framework_v3_manifest']['path']));native.update(at=utcnow(),runtime_sources=sources,package_only_difference=e.reference(D/'PACKAGE_DIFFERENCE_ACCEPTED.json'))
atomic_json(D/'framework-v3-native-package.json',native)
doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],phase_runtime_sources=sources,package_only_difference=e.reference(D/'PACKAGE_DIFFERENCE_ACCEPTED.json'))
doc['accepted_evidence']['package_only_import_smoke']=e.reference(D/'PACKAGE_DIFFERENCE_ACCEPTED.json')
atomic_json(D/'ACCEPTANCE_REUSE_PACKAGE.json',doc);reuse=envelope(doc,e.reference(D/'ACCEPTANCE_REUSE_PACKAGE.json'))
cfg.update(framework_v3_manifest=e.reference(D/'framework-v3-native-package.json'),acceptance_reuse=reuse)
atomic_json(D/'native-template-package.json',cfg)
p.update(acceptance_reuse=reuse,remote_configuration_template=e.reference(D/'native-template-package.json'),package_only_difference=e.reference(D/'PACKAGE_DIFFERENCE_ACCEPTED.json'))
atomic_json(R/'research/autonomy/state.json',s);validate_local(R,reuse)
c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),TR16=p,budget_snapshot=s['budget_used']);atomic_json(R/'research/autonomy/latest-continuation.json',c)
print(json.dumps({'package_compacted':True,'removed':removed,'isolated_imports':True,'sources':len(files)}))
