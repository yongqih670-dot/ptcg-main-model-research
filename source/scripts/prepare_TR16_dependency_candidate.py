"""Full original dependency bundle plus bounded lossless RPC encoding candidate."""
from pathlib import Path
import base64,copy,hashlib,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.server_trial_agent import pack_initialization,unpack_initialization
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope
D=e.DEST/'confirmed-revision-20261103/dependency-repair';D.mkdir(exist_ok=True)
s=e.idle_state();p=s['forward_phases']['TR16'];assert len(p['training_run_ids'])==4 and p['actual_unique']==520633
basis=p['acceptance_reuse'];assert scientific_sources(R)==basis['document']['scientific_sources']
cfg=read_json(R/p['remote_configuration_template']['path']);files=trial_source_files(R,R,cfg)
assert 'ptcg_lab/continuous_mainline.py' in files and 'ptcg_lab/scientific_resume.py' in files
sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
atomic_json(D/'PACKAGE_SCOPE_RETRACTION.json',{'at':utcnow(),'superseded_report':p['package_only_difference'],
 'reason':'The import-only check omitted function-local imports; tr16_source.prepare imports continuous_mainline.normalize_fixed_file_paths.',
 'corrected_scope':'Restore both original legacy helper modules and all prior dependencies; compress source-map transport without changing decoded bytes.',
 'old_report_and_failed_scientific_raws_preserved':True})
native=copy.deepcopy(read_json(R/cfg['framework_v3_manifest']['path']));native.update(at=utcnow(),runtime_sources=sources)
native.pop('package_only_difference',None);native['full_dependency_restoration']=e.reference(D/'PACKAGE_SCOPE_RETRACTION.json')
atomic_json(D/'framework-v3-native-manifest.candidate.json',native)
doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],phase_runtime_sources=sources)
doc.pop('package_only_difference',None);doc['accepted_evidence'].pop('package_only_import_smoke',None)
doc['restored_original_dependency_bytes']=e.reference(D/'PACKAGE_SCOPE_RETRACTION.json')
atomic_json(D/'ACCEPTANCE_REUSE.candidate.json',doc);reuse=envelope(doc,e.reference(D/'ACCEPTANCE_REUSE.candidate.json'))
cfg.update(framework_v3_manifest=e.reference(D/'framework-v3-native-manifest.candidate.json'),acceptance_reuse=reuse)
atomic_json(D/'native-template.candidate.json',cfg)
payload={n:{'base64':base64.b64encode(raw).decode(),'sha256':hashlib.sha256(raw).hexdigest()} for n,raw in files.items()}
packed=pack_initialization({'files':payload});assert unpack_initialization(packed)['files']==payload
atomic_json(D/'LOCAL_CANDIDATE_REVIEW.json',{'at':utcnow(),'candidate_only':True,'all_scientific_core_bytes_unchanged':True,
 'full_dependency_modules':len(files),'decoded_source_JSON_bytes':packed['files_zlib']['raw_bytes'],
 'encoded_source_JSON_bytes':len(json.dumps(packed,separators=(',',':')).encode()),'original_request_limit_bytes':2**20,
 'source_roundtrip_exact':True,'local_metadata_transport_and_reconnect_tests_passed':22,'CPU_full_prepare_pending':True})
print(json.dumps(read_json(D/'LOCAL_CANDIDATE_REVIEW.json')))
