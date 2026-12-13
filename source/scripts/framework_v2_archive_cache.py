"""Reuse verified unchanged bytes through the receiver's existing target path.

Never creates an ACK or contacts a server. The original controller verifies
the published gzip against the actual future row and issues the new ACK.
Only the frozen input/CPU-reference SHA pool is eligible, never new outputs.
"""
from pathlib import Path
import argparse,gzip,hashlib,json,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_ack import archive_root,safe_target,publication_path,validate_ack,sync_directory
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
def create_plan():
    target=OUT/'UNCHANGED_ARCHIVE_CACHE_PLAN.json'
    if target.exists():return read_json(target)
    fixed=read_json(OUT/'performance-fixture.json');cpu=read_json(OUT/'checkpoint-config.json')['framework_v2_acceptance']
    eligible={r['sha256']:r['bytes'] for r in fixed['references'] if r['key'].startswith(('tape-','summary-')) or r['key']=='parent'}
    for row in cpu['required_references']:eligible[row['sha256']]=row['bytes']
    sources={}
    for run_id in ['20261028T060043Z_tr12-volume-segment-001_a709d8','20261028T120947Z_tr12-volume-segment-002-timed_f86562']:
        folder=ROOT/'runs'/run_id/'online-archive'
        for p in (folder/run_id/'acks').glob('*.json'):
            ack=read_json(p);digest=ack['sha256']
            if digest not in eligible or digest in sources or not ack.get('storage'):continue
            validate_ack(ack,ack['run_id'],ack['lease_epoch'],ack['object'],digest,eligible[digest],ack['sequence'])
            source=archive_root(folder)/ack['archive_relative']
            assert source.is_file() and source.stat().st_size==ack['storage']['bytes']
            sources[digest]={'raw_bytes':eligible[digest],'kind':'previous_full_hash_ACK_gzip',
                'archive_root':folder.relative_to(ROOT).as_posix(),'ack':ack,'source_ACK':ref(p)}
    # A tiny unarchived league JSON can still be reused from the complete
    # accepted raw fixture; its new compressed representation is local only.
    raw_refs={r['sha256']:ROOT/r['local_proof_path'] for r in cpu['required_references']}
    local=OUT/'unchanged-raw-gzip-cache';local.mkdir(exist_ok=True)
    for digest,size in eligible.items():
        if digest in sources:continue
        p=raw_refs.get(digest)
        if p is None:continue
        assert p.is_file() and p.stat().st_size==size and sha256(p)==digest
        destination=local/(digest+'.gz')
        if not destination.exists():
            with p.open('rb') as source,destination.open('xb') as encoded:
                with gzip.GzipFile(fileobj=encoded,mode='wb',filename='',mtime=0,compresslevel=1) as stream:
                    for data in iter(lambda:source.read(2**20),b''):stream.write(data)
                encoded.flush();os.fsync(encoded.fileno())
        sources[digest]={'raw_bytes':size,'kind':'accepted_unchanged_raw_fixture',
            'path':destination.relative_to(ROOT).as_posix(),'compressed_bytes':destination.stat().st_size,
            'compressed_sha256':sha256(destination),'raw_source':ref(p)}
    assert set(sources)==set(eligible),set(eligible)-set(sources)
    plan={'at':utcnow(),'scope':'Frozen unchanged original replay inputs and16CPU recovery references only',
        'source_count':len(sources),'sources':sources,
        'eligible_original_raw_bytes':sum(eligible.values()),
        'same_pool_for_all_four_arms':True,'new_replay_update_outputs_eligible':False,
        'receiver_will_reverify_full_raw_and_compressed_SHA_before_new_lease_ACK':True,
        'ACKs_created_by_this_helper':0,'server_calls':0}
    atomic_json(target,plan);return plan
def apply(run_id):
    plan=create_plan();state=read_json(ROOT/'research/autonomy/state.json')
    assert run_id in state['engineering_scopes']['framework_efficiency_v2']['run_ids']
    run=(ROOT/'runs'/run_id).resolve();assert run.parent==ROOT/'runs'
    config=read_json(run/'config.json');spec=config['framework_v2_acceptance'];assert spec['kind']=='fixed_replay_comparison'
    assert not (run/'remote-job.json').exists(),'Apply cache only before any recorded service start; never race receiver'
    folder=archive_root(run/'online-archive');case=f"{spec['case']}-{spec['repeat']}";roles=[case]
    if spec.get('prior_CPU_recovery'):roles.append('cpu-recovery')
    rows=[]
    for digest,value in plan['sources'].items():
        if value['kind']=='previous_full_hash_ACK_gzip':
            ack=value['ack'];assert sha256(ROOT/value['source_ACK']['path'])==value['source_ACK']['sha256']
            source=archive_root(ROOT/value['archive_root'])/ack['archive_relative'];size=ack['storage']['bytes']
        else:source=ROOT/value['path'];size=value['compressed_bytes']
        assert source.is_file() and source.stat().st_size==size
        for role in roles:
            if role=='cpu-recovery' and digest not in {r['sha256'] for r in read_json(OUT/'checkpoint-config.json')['framework_v2_acceptance']['required_references']}:continue
            relative=f'{run_id}/objects/framework-v2-objects/{role}/{digest}.bin.gz';dest=safe_target(folder,relative)
            dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():assert dest.stat().st_size==size
            else:os.link(publication_path(source),publication_path(dest));sync_directory(dest.parent)
            rows.append({'role':role,'sha256':digest,'raw_bytes':value['raw_bytes'],'compressed_bytes':size,'destination':relative})
    supplement=OUT/'FIXED_PARENT_MODEL_CACHE_SUPPLEMENT.json'
    if supplement.exists():
        fixed=read_json(supplement);expected=fixed['object'];assert fixed['model_version']==11 and not fixed['new_updated_v12_outputs_eligible']
        # The first case's shared preparation archives this unchanged parent.
        # Later cases reuse exactly these verified bytes, never a v12 update.
        for previous in state['engineering_scopes']['framework_efficiency_v2']['run_ids']:
            old=ROOT/'runs'/previous/'online-archive'
            found=False
            for p in (archive_root(old)/previous/'acks').glob('*.json'):
                ack=read_json(p)
                if ack['sha256']!=expected['sha256'] or ack['bytes']!=expected['bytes'] or not ack['object'].startswith('framework-v2-objects/cpu-recovery/'):continue
                validate_ack(ack,previous,ack['lease_epoch'],ack['object'],expected['sha256'],expected['bytes'],ack['sequence'])
                source=archive_root(old)/ack['archive_relative'];assert source.is_file() and source.stat().st_size==ack['storage']['bytes']
                relative=f"{run_id}/objects/framework-v2-objects/{case}/{expected['sha256']}.bin.gz";dest=safe_target(folder,relative);dest.parent.mkdir(parents=True,exist_ok=True)
                if not dest.exists():os.link(publication_path(source),publication_path(dest));sync_directory(dest.parent)
                rows.append({'role':case,'sha256':expected['sha256'],'raw_bytes':expected['bytes'],
                    'compressed_bytes':ack['storage']['bytes'],'destination':relative,'fixed_parent_supplement':True,
                    'previous_complete_ACK':{'path':str(p),'commit_id':ack['commit_id']}})
                found=True;break
            if found:break
    proof={'at':utcnow(),'run_id':run_id,'before_service_start':True,'cache_plan':ref(OUT/'UNCHANGED_ARCHIVE_CACHE_PLAN.json'),
        'published_gzip_aliases':rows,'new_ACKs_created':0,'new_network_payload_received':0,
        'original_controller_receiver_unchanged':True,'original_bytes_modified_or_deleted':False}
    if supplement.exists():proof['fixed_parent_supplement']=ref(supplement)
    atomic_json(run/'unchanged-archive-cache-prepared.json',proof)
    print({'run_id':run_id,'unchanged_gzip_targets_prepared':len(rows),'ACKs_created':0,
        'original_receiver_will_verify_and_issue_actual_lease_ACK':True})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run');p.add_argument('--create-plan',action='store_true');a=p.parse_args()
    if a.run:apply(a.run)
    else:
        plan=create_plan();print({'unchanged_pool_sources':plan['source_count'],'original_raw_bytes':plan['eligible_original_raw_bytes'],'new_outputs_eligible':False})
