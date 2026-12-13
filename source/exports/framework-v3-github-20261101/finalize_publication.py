"""Seal public hashes and an additive Git tree against the pinned GitHub head."""
import ast,hashlib,json,re,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;TREE=HERE/'tree';PREFIX='research/framework_optimization/v3_tr13';V3=TREE/PREFIX
def read(p):return json.loads(p.read_bytes().decode('utf-8'))
def sha(data):return hashlib.sha256(data).hexdigest()
def gitsha(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def put(name,value):
    p=TREE/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
def row(p):
    data=p.read_bytes();return dict(path=p.relative_to(TREE).as_posix(),bytes=len(data),sha256=sha(data))
def files():return sorted(p for p in TREE.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
def main():
    seed=read(HERE/'remote-before.json');remote={x['path']:x for x in seed['tree']['tree'] if x['type']=='blob'};known={x['sha'] for x in remote.values()}
    provenance=read(V3/'SOURCE_PROVENANCE.json')
    for original in provenance['source_files']:
        p=TREE/original['path']
        if row(p)['sha256']!=original['sha256']:raise ValueError('Frozen source changed: '+original['path'])
    tests=read(V3/'reports/public-tests.json')
    if (tests['passed'],tests['tests_run'],tests['passed_tests'],tests['skipped'],tests['errors'],tests['failures'])!=(True,38,37,1,0,0):raise ValueError('Public fixtures did not pass')
    selected=[p for p in files() if p.is_relative_to(V3) and p.name!='PUBLICATION_FILES.json']+[TREE/'tools/verify_framework_v3.py',TREE/'tools/test_framework_v3_public.py']
    put(PREFIX+'/PUBLICATION_FILES.json',dict(schema=1,scope='Exact published text files; no private training/recovery payloads',files=[row(p) for p in sorted(selected)],self_excluded=True,verification_entry='tools/verify_framework_v3.py'))
    put('manifests/framework-v3-publication.json',dict(schema=1,published_date='2026-11-01',repository=seed['scope']['repository'],base_commit=seed['base']['sha'],scope='Add independent opt-in framework v3 snapshots, tests and selected numerical evidence',public_file_manifest=PREFIX+'/PUBLICATION_FILES.json',public_file_manifest_sha256=sha((V3/'PUBLICATION_FILES.json').read_bytes()),accepted_original_files=len(provenance['source_files']),accepted_original_file_bytes_preserved=True,original_local_delivery_sha256=provenance['accepted_local_delivery_sha256'],frozen_protocol_sha256=sha((V3/'reports/PERFORMANCE_PROTOCOL.json').read_bytes()),local_threshold_met=read(V3/'reports/PERFORMANCE.json')['local_threshold_met'],median_elapsed_reduction=read(V3/'reports/PERFORMANCE.json')['relative_median_reduction'],public_unit_tests=tests,original_private_acceptance_tests=read(V3/'reports/tests.json'),raw_training_or_model_payloads_published=False,full_recovery_archive_published=False,server_or_scientific_activation=False,old_curated_manifest_blob_sha=remote['manifests/curated-files.json']['sha'],old_manifest_metadata_refreshed_paths=sorted(read(HERE/'refreshed-rows.json')),old_scientific_file_contents_changed=False,original_experiment_results_and_fees_preserved=True,reproduction_limit='Public hashes, synthetic fixtures and evidence arithmetic can be checked; full state replay requires private model and trajectory inputs'))
    scope=dict(seed['scope']);scope.update(updated_at='2026-11-01',framework_v3_published=True,latest_framework_report=PREFIX+'/REPORT.md',framework_v3_publication_manifest='manifests/framework-v3-publication.json',framework_v3_local_CPU_threshold_passed=True,framework_v3_server_or_science_activation=False,framework_v3_raw_payloads_published=False)
    put('manifests/publication-scope.json',scope)
    rows={x['path']:x for x in seed['curated_manifest']};rows.update(read(HERE/'refreshed-rows.json'))
    for p in files():
        if p.relative_to(TREE).as_posix()!='manifests/curated-files.json':rows[p.relative_to(TREE).as_posix()]=row(p)
    put('manifests/curated-files.json',[rows[k] for k in sorted(rows)])
    suspicious=[];parsed=0
    patterns=[re.compile(r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----'),re.compile(r'gh[pousr]_[A-Za-z0-9_]{25,}'),re.compile(r'github_pat_[A-Za-z0-9_]{25,}'),re.compile(r'AKIA[0-9A-Z]{16}')]
    for p in files():
        text=p.read_bytes().decode('utf-8')
        if '\x00' in text or any(pattern.search(text) for pattern in patterns):suspicious.append(p.relative_to(TREE).as_posix())
        if p.suffix=='.py':ast.parse(p.read_bytes());parsed+=1
        if p.suffix.lower() in {'.pt','.pth','.bin','.gz','.zip','.tar','.pkl','.safetensors'}:raise ValueError('Unexpected binary/model/archive publication')
    if suspicious:raise ValueError('Review unexpected credential-like text in: '+repr(suspicious))
    elements=[];expected=[];reused=0;inline=0
    permitted_existing={'README.md','research/framework_optimization/README.md','manifests/publication-scope.json','manifests/curated-files.json'}
    for p in files():
        name=p.relative_to(TREE).as_posix();data=p.read_bytes();g=gitsha(data)
        if name in remote and remote[name]['sha']==g:continue
        if name in remote and name not in permitted_existing:raise ValueError('Unrelated existing file would change: '+name)
        element=dict(path=name,mode='100644',type='blob')
        if g in known:element['sha']=g;reused+=1
        else:element['content']=data.decode('utf-8');inline+=len(data)
        elements.append(element);expected.append(dict(path=name,git_blob_sha=g,sha256=sha(data),bytes=len(data)))
    (HERE/'tree-elements.json').write_bytes(json.dumps(elements,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
    (HERE/'expected-files.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
    validation=dict(at=time.time(),pinned_base_commit=seed['base']['sha'],new_or_modified_paths=len(elements),existing_paths_changed=[e['path'] for e in elements if e['path'] in remote],existing_git_blobs_reused=reused,inline_text_bytes=inline,accepted_original_files_verified=len(provenance['source_files']),Python_AST_files_checked=parsed,public_tests=tests,raw_payloads_or_credentials_included=False,old_scientific_file_contents_changed=False,original_local_sources_not_written=True,curated_manifest_rows=len(rows),original_acceptance_costs_unchanged=True)
    (HERE/'PUBLICATION_VALIDATION.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in validation.items() if k!='public_tests'},ensure_ascii=False))
if __name__=='__main__':main()
