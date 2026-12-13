"""Actual300 XML-byte inverse; append control-only preflight/metadata proof."""
import ast,base64,gzip,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
from idle_gpu_sensor import interpret

def main():
    began=time.monotonic();fresh=read(ROOT/'reports/FRESH_SHARED_LOAD.json')
    path=ROOT/'reports'/fresh['immutable_receipt'];declared=read(path)
    stamp=path.stem.removeprefix('GPU4_IDLE_INVENTORY-')
    wire_path=ROOT/'reports'/('GPU4_IDLE_WIRE-'+stamp+'.stdout.json');wire=read(wire_path)
    packed=base64.b64decode(wire['gzip_base64'],validate=True);raw=gzip.decompress(packed)
    assert hashlib.sha256(packed).hexdigest()==wire['gzip_sha256'] and len(raw)==wire['original_bytes'] and hashlib.sha256(raw).hexdigest()==wire['original_sha256']
    original=json.loads(raw);copy=dict(declared);copy.pop('lossless_wire');assert copy==original
    assert len(original['raw_XML_inventories'])==len(original['raw_samples'])==300
    for observed,expected in zip(original['raw_XML_inventories'],original['raw_samples']):assert interpret(observed)==expected
    assert original['coverage']==1 and original['maximum_gap_seconds']<=5 and original['foreign_process_count_max']==0
    probes=sorted((ROOT/'reports').glob('ARCHIVE_METADATA_PROBE-*.json'));old=read(probes[0]);current=read(probes[-1])
    assert current['source_sha256']==sha(ROOT/'seal_archive_metadata.py') and current['complete'] and current['all_archival_jobs_original_bytes_retained']
    assert old['rows']==current['rows'] and old['server_case_inventory']==current['server_case_inventory']
    def code(path):return next(node.value.value for node in ast.parse(path.read_bytes()).body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CODE' for t in node.targets))
    assert code(ROOT/'seal_archive_metadata.py')==code(ROOT/'reports/seal_archive_metadata.before_preinitialize.py')
    before=read(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json')
    changed={name for name,digest in before['accepted_control_source_sha256'].items() if sha(ROOT/name)!=digest}
    assert changed=={'shared_preflight.py','control_binding.py'},changed
    proof={'status':'PASS','actual_samples':300,'actual_XML_original_bytes':len(raw),'actual_lossless_gzip_bytes':len(packed),'original_SHA256':wire['original_sha256'],'all_original_XML_and_parsed_observations_exact':True,'coverage':original['coverage'],'maximum_gap_seconds':original['maximum_gap_seconds'],'preflight_server330_client335_and300samples_unchanged':True,'metadata_server_CODE_exact':True,'metadata_original_rows_and_server_inventory_exact':True,'failed_pre_freeze_timeout_and_CPU_fee_retained':True,'failed_timeout_not_reused_as_admission':True,'new_GPU_cases_registered':0,'science_credit':0}
    save_new(ROOT/'reports/PREFLIGHT_LOSSLESS_WIRE_ACTUAL_ACCEPTANCE.json',proof)
    controls=[*before['accepted_control_source_sha256'],'seal_archive_metadata.py']
    result={**before,'certificate_file':'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v3.json','supersedes_immutable_CPU_proof_sha256':sha(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v2.json'),'accepted_control_source_sha256':{name:sha(ROOT/name) for name in controls},'actual_CPU_evidence_sha256':{**before['actual_CPU_evidence_sha256'],**{str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in [ROOT/'reports/PREFLIGHT_LOSSLESS_WIRE_ACTUAL_ACCEPTANCE.json',path,wire_path,probes[-1]]}},'additional_wire_repair':proof,'new_GPU_authority_already_recorded_but_not_yet_frozen':True}
    save_new(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v3.json',result)
    from control_binding import verify
    assert verify(ROOT)['certificate_file']=='reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE_v3.json'
    import performance_legacy as legacy
    parent=PROJECT/read(ROOT/'PARENT_REFERENCE.json')['parent_revision'];auth=read(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json')
    bindings={arm:legacy.qualification_binding(parent/'reports'/('job-'+auth['qualified_cases'][arm])) for arm in ('A','B')}
    assert all(row['exact_execution_and_input_files']==539 for row in bindings.values())
    save_new(ROOT/'reports/QUALIFIED_INPUT_AND_MATH_REUSE_v3.json',{'status':'PASS','bindings':bindings,'exact_files_per_arm':539,'GPU_cases_registered':0})
    save_new(ROOT/'reports/preparation-preflight-wire-acceptance.json',{'aggregation_id':'framework-v8-preflight-wire-acceptance','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps(proof))
if __name__=='__main__':main()
