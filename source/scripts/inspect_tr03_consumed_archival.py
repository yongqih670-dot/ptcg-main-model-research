"""Prepare bounded consumed-trajectory archival evidence without removing files."""
import gzip,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.evidence_tiering import TR03_SOURCE,owned_path
from ptcg_lab.local_cache_retirement import windows_security,identity
from ptcg_lab.local_trajectory_archive import check_scope
from ptcg_lab.archive_ack import publication_path

p=Path(__file__).resolve().parents[1];source=p/'runs'/TR03_SOURCE
tokens=read_json(p/'research/autonomy/evidence-locations.json')['trusted_execution_tokens'];sid,owner=windows_security()
if hashlib.sha256(sid.encode()).hexdigest() not in tokens.values():raise ValueError('Unknown actual inspection identity')
rows=[]
for path in sorted((source/'series').glob('[0-9]'*6+'.json'))[:256]:
    summary=read_json(path);trajectory=owned_path(p,source/summary['trajectory_path'],tokens,owner)
    if summary['statuses']!=['DONE','DONE'] or int(summary['policy_version'])>=32:raise ValueError('Not a consumed complete original BO3')
    rows.append({'target':trajectory.relative_to(Path(publication_path(p))).as_posix(),'bytes':trajectory.stat().st_size,'sha256':summary['trajectory_sha256'],
        'file_identity':identity(trajectory),'owner_token_sha256':hashlib.sha256(owner(trajectory).encode()).hexdigest(),'summary_sha256':sha256(path)})
if len(rows)!=256:raise ValueError('Expected bounded first256 original completeBO3')
protected={(source/n).relative_to(p).as_posix():sha256(source/n) for n in ['metrics.json','model.pt','checkpoint.pt','config.json','attempts.json','training-updates.json','source-manifest.json']}
metrics=read_json(source/'metrics.json')
for row in metrics['league_snapshots']:protected[(source/row['path']).relative_to(p).as_posix()]=row['sha256']
probes=[]
for row in [rows[0],rows[-1]]:
    raw=(p/row['target']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=row['sha256']:raise ValueError('Actual probe full original SHA differs')
    encoded=gzip.compress(raw,compresslevel=1,mtime=0)
    if gzip.decompress(encoded)!=raw:raise ValueError('Actual lossless original reconstruction differs')
    probes.append({'path':row['target'],'raw_bytes':len(raw),'encoded_bytes':len(encoded),'raw_sha256':row['sha256'],'encoded_sha256':hashlib.sha256(encoded).hexdigest(),'actual_exact_reconstruction':True})
proof={'at':utcnow(),'inspection_only':True,'any_file_removed':False,'trusted_execution_tokens':tokens,'rows':rows,
    'protected_evidence':protected,'source_closed_hypothesis':'TR03','raw_files':len(rows),'raw_bytes':sum(r['bytes'] for r in rows),
    'all256_full_SHA_verification_and_archival_actually_executed':False,'actual_two_original_compression_probes':probes,
    'activation_requirement':'After currentheavyjob terminal and lease reconciled; one controlledlocalCPU archival job<=900s, original fullSHA+encodedSHA+fullrawreconstruction+durable perfilecatalog before owned unlink, then all256 actual productionreadbacks. No scientific raw run or threshold changes.'}
check_scope(p,{'source_run_id':TR03_SOURCE},proof)
out=p/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json'
if out.exists():raise ValueError('Existing inspection evidence is immutable')
atomic_json(out,proof)
print({'evidence':str(out),'raw_files':len(rows),'raw_GiB':proof['raw_bytes']/2**30,'actual_two_probes':probes,'any_file_removed':False})
