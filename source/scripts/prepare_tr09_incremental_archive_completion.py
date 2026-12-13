"""One final bounded incremental evidence return; no training retry allowance."""
import argparse,gzip,sys,time
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.shared_server_safety import validate_shared_server_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.tr09_recovery_analysis import FIRST


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--register',action='store_true');args=ap.parse_args()
    root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp);policy=read_json(root/'research/autonomy/policy.json')
    identity='TR09_FIRST_FULL_TERMINAL_ARCHIVE';row=s['research_stage']['engineering_tasks'][identity]
    original='20261026T180229Z_tr09-original-full-evidence_0b9602';active='20261026T180617Z_tr09-cold-archive-clock-repair_ef0b0a'
    if row['run_ids']!=[original,active]:raise ValueError('Only actual two read-only attempts may use finalincremental completion')
    c=read_json(root/'runs'/active/'config.json');cp=root/'configs/tr09-final-incremental-archive.json'
    if not args.register:
        copyrun=root/'runs/20261026T172328Z_hdd2-lossless-copy_7d098a';mp=copyrun/'full-copy-manifest.json.gz'
        if sha256(mp)!=read_json(copyrun/'metrics.json')['progress']['manifest_sha256']:raise ValueError('Actual copy SHA manifest changed')
        with gzip.open(mp,'rt',encoding='utf-8') as f:manifest=__import__('json').load(f)
        prefix='jobs/'+FIRST+'/';known={r['path'][len(prefix):]:r for r in manifest['files'] if r['path'].startswith(prefix) and r['type']=='file'}
        base=root/'runs'/FIRST/'online-archive';ack_by_hash={}
        for p in base.rglob('acks/*.json'):
            a=read_json(p);ack_by_hash.setdefault(a['sha256'],(p,a))
        inventory=read_json(root/c['source_inventory_evidence']['path'])['actual'];reuse=[]
        for r in inventory['rows']:
            frozen=known[r['path']];entry=ack_by_hash.get(frozen['sha256'])
            if entry is None:continue
            apath,ack=entry
            if ack['bytes']!=r['bytes'] or frozen['identity'][2]!=r['bytes']:raise ValueError('Exact original byte size changed')
            reuse.append({'path':r['path'],'bytes':r['bytes'],'sha256':frozen['sha256'],
                'archive_root':base.relative_to(root).as_posix(),'ACK':{'path':apath.relative_to(root).as_posix(),'sha256':sha256(apath)}})
        first=read_json(root/'runs'/original/'experiment.json');deadline=datetime.fromisoformat(first['created_at']).timestamp()+1260
        c.update(archive_source_sha256=sha256(root/'ptcg_lab/server_archive.py'),archive_repair_parent_run_ids=[original,active],
            archive_scope_seconds_max=1260,archive_original_absolute_deadline=deadline,reuse_compressed_local_sources=reuse,
            primary_change='One final incrementalread-only evidence phase. Originalarchive window900->1260s forward(+360max), existingcompute budgetunchanged, alloldfailedcosts retained. Decode existingfullACK+gzip originals once, servercoldhash eachcurrentfile, hardlink locally; no retraining.')
        atomic_json(cp,c);print({'prepared_only':True,'source_files_reused':len(reuse),
            'existing_durable_original_bytes':sum(r['bytes'] for r in reuse),'remaining_wire_raw_bytes':inventory['bytes']-sum(r['bytes'] for r in reuse),
            'forward_archive_window_seconds':[900,1260],'maximum_additional_readonly_CPU_seconds':360,'state_changed':False});return
    if s.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect existing archive first')
    validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s);c=read_json(cp)
    metrics=root/'runs'/active/'metrics.json'
    if metrics.exists() and read_json(metrics).get('complete'):raise ValueError('Archive already complete; no extra phase needed')
    spent=sum(a['seconds'] for rid in [original,active] for a in read_json(root/'runs'/rid/'attempts.json'))
    if c['archive_source_sha256']!=sha256(root/'ptcg_lab/server_archive.py'):raise ValueError('Prepared incremental archive source changed')
    remaining=min(360,c['archive_original_absolute_deadline']-time.time(),1260-spent)
    if remaining<120:raise ValueError('Final finite completion window exhausted')
    prior=root/row['preregistration_path'];p=read_json(prior);pp=root/f'research/autonomy/preregistrations/{identity}-final-incremental-evidence-phase.json'
    if pp.exists():raise RuntimeError('Final incremental allowance cannot reset')
    atomic_json(pp,{**p,'at':utcnow(),'max_raw_runs':3,'forward_additional_readonly_phase_max':1,
        'original_archive_scope_seconds':900,'forward_scope_seconds_max':1260,'maximum_added_readonly_CPU_seconds':360,
        'archive_original_absolute_deadline':c['archive_original_absolute_deadline'],'prior_actual_seconds_retained':spent,
        'config_hashes':[*p['config_hashes'],canonical_hash(c)],'prior_plan':{'path':prior.relative_to(root).as_posix(),'sha256':sha256(prior)},
        'no_scientific_attempt_run_budget_or_stop_reset':True,'no_further_completion_extension_under_this_record':True})
    row.update(preregistration_path=pp.relative_to(root).as_posix(),preregistration_sha256=sha256(pp))
    validate_stage_job(root,c,policy,s,False,False);validate_shared_server_job(root,c,s);atomic_json(sp,s)
    print({'config':str(cp),'wall_seconds_max':int(remaining),'all_prior_CPU_seconds':spent,'new_scientific_runs':0})


if __name__=='__main__':main()
