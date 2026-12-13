"""Register terminal-only archive completion; retain all remote originals."""
import sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.volume_scope import AUTH,PARENT
from scripts.TR12_acceptance_steps import engineering
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

def main():
    started=time.monotonic();sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    assert read_json(ROOT/'research/autonomy/TR12_TRAINING_STOPPED_BY_USER.json')['training_stopped_by_user']
    assert not s.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT,s)
    rid=s['forward_phases']['TR12']['training_run_ids'][-1];source=ROOT/'runs'/rid
    obs=read_json(sorted((source/'controller-failure-observations').glob('*.json'))[-1])
    inv=ROOT/f'research/autonomy/engineering/terminal-archive-inventory-{rid}.json';measured=read_json(inv)['actual']
    known=dict(measured['required_hashes']);catalogue={}
    sources=[PARENT,*s['forward_phases']['TR12']['training_run_ids'],*s['forward_phases']['TR12']['engineering_run_ids']]
    for parent in sources:
        archive=ROOT/'runs'/parent/'online-archive'
        for ap in sorted((archive/parent/'acks').glob('*.json')):
            ack=read_json(ap);assert ack['run_id']==parent
            catalogue.setdefault(ack['sha256'],(archive,ap,ack))
            if parent==rid:known[ack['object']]=ack['sha256']
    for name,row in obs['files'].items():known[name]=row['sha256']
    for point in obs['files']['checkpoint-commits/index.json']['data']['commits']:
        for row in [point['checkpoint'],point['prefix'],*point['pending']]:known[row['path']]=row['sha256']
    for row in obs['files']['league.json']['data']['snapshots']:known[row['path']]=row['sha256']
    # ACK catalogues also contain objects legitimately retired from the server.
    # They remain recovery evidence, but cannot be mandatory terminal paths.
    terminal_paths={row['path'] for row in measured['rows']}
    known={name:digest for name,digest in known.items() if name in terminal_paths}
    reuse=[]
    for row in measured['rows']:
        digest=known.get(row['path'])
        if digest not in catalogue:continue
        archive,ap,ack=catalogue[digest];assert ack['bytes']==row['bytes']
        reuse.append({'path':row['path'],'sha256':digest,'bytes':row['bytes'],
            'archive_root':archive.relative_to(ROOT).as_posix(),
            'ACK':{'path':ap.relative_to(ROOT).as_posix(),'sha256':sha256(ap)}})
    base=read_json(source/'config.json');cfg={k:base[k] for k in ['project_path','project_id','host','port','user','identity_file']}
    cfg.update(job_kind='server_artifact_archive',hypothesis_id='TR12_TERMINAL_ARCHIVE_002',source_run_id=rid,
        source_root=base['server_project_root'],workers=1,no_training_updates=True,server_read_only=True,
        archive_source_sha256=sha256(ROOT/'ptcg_lab/server_archive.py'),
        source_terminal_evidence={'path':(source/'remote-terminal.json').relative_to(ROOT).as_posix(),'sha256':sha256(source/'remote-terminal.json')},
        maximum_source_files=2048,source_inventory_evidence={'path':inv.relative_to(ROOT).as_posix(),'sha256':sha256(inv)},
        lossless_wire_compression=True,required_hashes=known,reuse_compressed_local_sources=reuse,
        primary_change='Complete the exact early-stop terminal inventory, reuse durable full-hash originals, no scientific updates or deletion.',
        success_criteria='All1480 files and885907082 original bytes verified with exact SHA and fsync; both recovery points and originals retained.')
    cp=ROOT/'configs/TR12/terminal-archive-002.json';engineering(s,cfg,cp)
    elapsed=time.monotonic()-started;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    s.setdefault('engineering_events',[]).append({'at':utcnow(),'event':'TR12_EARLY_STOP_ARCHIVE_REGISTRATION','budget_hypothesis_id':'TR12','CPU_seconds':elapsed})
    atomic_json(sp,s)
    print({'config':str(cp),'reuse_files':len(reuse),'raw_bytes_avoided':sum(r['bytes'] for r in reuse)})
if __name__=='__main__':main()
