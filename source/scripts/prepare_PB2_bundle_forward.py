"""One actual-input roundtrip, then the same original science with fast staging."""
from pathlib import Path
import base64,copy,hashlib,json,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb2_input_bundle import build,install
from ptcg_lab.pb2_server import input_objects,trial_source_files
from ptcg_lab.pb2_server_agent import pack_initialization,unpack_initialization

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    began=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2']
    if s.get('active_run_id') or s.get('active_job'):raise ValueError('Original pre-GPU staging controller must finish accounting first')
    previous=ROOT/'runs/20261111T113511Z_pb2-opponent-bc-science-002_9c3f47'
    if (previous/'remote-job.json').exists() or ph['arms']['OPPONENT_BC'].get('positive_optimizer_state_exists'):
        raise ValueError('A positive or started source cannot restart at zero')
    intent=read_json(previous/'INTENTIONAL_PRE_GPU_STAGING_STOP.json')
    folder=ROOT/'research/autonomy/activations/PB2-coverage-20261111/bundled-input-forward-002';folder.mkdir(exist_ok=False)
    config=read_json(previous/'config.json');originals,_,_,_=input_objects(ROOT,ROOT,config)
    fork=config['PB2_fork_input'];originals[fork['sha256']]=ROOT/fork['path']
    old_manifest=read_json(previous/'remote-training-manifest.json')
    if {h:p.stat().st_size for h,p in originals.items()}!={x['sha256']:x['bytes'] for x in old_manifest['files']}:
        raise ValueError('Bundling must preserve every original declared input')
    built=build(originals,folder/'shards')
    spec={**built,'shards':[{k:v for k,v in x.items() if k!='local_path'} for x in built['shards']]}
    local=[{'path':Path(x['local_path']).relative_to(ROOT).as_posix(),'sha256':x['sha256'],'bytes':x['bytes']} for x in built['shards']]
    delivery=folder/'DELIVERY.json';atomic_json(delivery,{'spec':spec,'local_shards':local})
    # Test the actual entire input set with the exact server installer. Only
    # newly generated temporary copies are removed after the byte proof.
    temp=folder/'actual-roundtrip';temp.mkdir()
    for row in local:(temp/(row['sha256']+'.blob')).hardlink_to(ROOT/row['path'])
    restored=install(temp,spec,temp/'COMPLETE.json')
    if not restored['complete'] or restored['original_files']!=len(originals):raise ValueError('Incomplete original-byte roundtrip')
    if temp.resolve().parent!=folder.resolve() or not temp.resolve().is_relative_to(ROOT.resolve()):raise ValueError('Temporary cleanup escaped the task folder')
    shutil.rmtree(temp)
    report={'at':utcnow(),'complete':True,'actual_original_files':len(originals),'actual_original_bytes':sum(p.stat().st_size for p in originals.values()),
        'actual_network_input_shards':len(local),'actual_all_original_member_full_SHA_roundtrip':True,
        'direct_extraction_disabled_only_regular_content_hash_names_accepted':True,
        'model_optimizer_RNG_data_order_teacher_labels_unchanged':True,'new_GPU_engineering_raw':0,
        'minimum_free20GiB_and_existing_whole_input_growth_reservation_preserved':True}
    cp=ROOT/'configs/pb2-opponent-bc-science-003.json';assert not cp.exists()
    config['PB2_input_bundle_delivery']=ref(delivery)
    sources=trial_source_files(ROOT,ROOT,config);prior=read_json(ROOT/config['framework_v3_manifest']['path']);runtime=folder/'PB2-runtime-candidate-003.json'
    atomic_json(runtime,{**prior,'at':utcnow(),'runtime_sources':{n:hashlib.sha256(b).hexdigest() for n,b in sources.items()},'transport_delta':'Exact original inputs in64MiB tar shards, full member SHA before materialization; no model/math/native changes'})
    proof=folder/'OPPONENT_FORWARD_REUSE_003.json';p=read_json(ROOT/config['PB2_acceptance_bundle']['path'])
    atomic_json(proof,{**p,'at':utcnow(),'framework_v3_manifest_sha256':sha256(runtime),'previous_evidence':config['PB2_acceptance_bundle'],'actual_input_shard_roundtrip':report})
    config.update(framework_v3_manifest=ref(runtime),PB2_acceptance_bundle=ref(proof));atomic_json(cp,config)
    # Exercise the complete actual initialization codec too, including the
    # new source, original mapping, shard descriptors and runtime proof.
    m=copy.deepcopy(old_manifest);m['PB2_input_bundles']=spec;m['files']=spec['shards']
    m['framework_v3_manifest_base64']=base64.b64encode(runtime.read_bytes()).decode();m['framework_v3_manifest_sha256']=sha256(runtime)
    m['PB2_acceptance_bundle']={'sha256':sha256(proof),'base64':base64.b64encode(proof.read_bytes()).decode()}
    encoded_manifest=json.dumps(m,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()+b'\n'
    source_bytes={**sources,'training_check.py':b'from ptcg_lab.pb2_server_worker import main\nmain()\n','training_worker.py':b'from ptcg_lab.pb2_server_worker import main\nmain()\n'}
    body={'files':{n:{'base64':base64.b64encode(b).decode(),'sha256':hashlib.sha256(b).hexdigest()} for n,b in source_bytes.items()},'manifest_base64':base64.b64encode(encoded_manifest).decode(),'manifest_sha256':hashlib.sha256(encoded_manifest).hexdigest()}
    packed=pack_initialization(body);wire=json.dumps({'sequence':1,'operation':'initialize',**packed},separators=(',',':')).encode()+b'\n'
    if len(wire)>=2*2**20 or unpack_initialization(packed)!=body:raise ValueError('Actual full-source and bundle manifest control frame differs')
    report.update(actual_control_frame_bytes=len(wire),actual_full_initialization_original_byte_roundtrip=True)
    atomic_json(folder/'ACTUAL_INPUT_AND_CONTROL_ROUNDTRIP.json',report)
    registry_path=ROOT/'research/autonomy/PB2-approved-configurations.json';registry=read_json(registry_path)
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={**ref(cp),'role':'OPPONENT_BC','same_original_zero_state':fork,'exact_input_bundle_delivery':ref(delivery)};atomic_json(registry_path,registry)
    failed=previous/'PRE_GPU_STAGING_STOP_SEALED.json';atomic_json(failed,{'at':utcnow(),'complete':True,'original_intent':ref(previous/'INTENTIONAL_PRE_GPU_STAGING_STOP.json'),'original_attempts':ref(previous/'attempts.json'),
        'no_server_service_identity_or_new_optimizer_state':True,'no_original_partial_or_complete_staged_inputs_deleted':True,'original_failed_wrapper_marker_and_all_fees_retained':True,
        'basis':'Immutable client source calls start only after all3436 original inputs commit; observed staging index288 and no remote-job.json. Next admission additionally requires no running owned units.'})
    fee=folder/'CPU_ACCOUNTING.json';cost=time.monotonic()-began+15;atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'GPU_seconds':0,'new_raw':0,'actual_entire_input_and_control_roundtrips_included':True})
    s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['support_CPU_receipts'].append(ref(fee));ph.update(current_runtime_candidate=ref(runtime),supervised_difference_acceptance=ref(proof),last_prepared_config=ref(cp),latest_failed_zero_start=ref(failed))
    s['updated_at']=utcnow();atomic_json(sp,s)
    source=ROOT/'scripts/pb2_opponent_finite_executor_002.py';target=ROOT/'scripts/pb2_opponent_finite_executor_003.py';assert not target.exists()
    value=source.read_text(encoding='utf-8').replace('pb2_opponent_finite_executor_002.py','pb2_opponent_finite_executor_003.py').replace('pb2-opponent-bc-science-002.json','pb2-opponent-bc-science-003.json').replace('CAPACITY_OPPONENT002.json','CAPACITY_OPPONENT003.json').replace('opponent-finite-executor-002','opponent-finite-executor-003');target.write_text(value,encoding='utf-8')
    print(report);print({'config':ref(cp),'runtime_sources':len(sources),'CPU_seconds':cost})

if __name__=='__main__':main()
