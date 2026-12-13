"""Metadata-only proposal for a distinct closed TR03 block; never starts a job."""
import argparse,hashlib,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.evidence_tiering import TR03_SOURCE,owned_path
from ptcg_lab.local_cache_retirement import windows_security,identity
from ptcg_lab.archive_ack import publication_path
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.stage_control import validate_activation,validate_stage_job
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def finish_proposal(p,proof,proposed,identity_name):
    if not proof.exists() or proposed.exists():raise ValueError('Only a prepared exact inventory with no proposal may finish')
    c=read_json(p/'configs/tr03-consumed-256-lossless-archive.json')
    actual=p/'runs/20261026T120350Z_tr03-closed-256-lossless-archive_593f4d'
    if not read_json(actual/'metrics.json').get('complete'):raise ValueError('Prior actual same archiver proof missing')
    changes={}
    for relative,digest in c['execution_sources'].items():
        current=sha256(p/relative)
        if current==digest:continue
        if relative!='scripts/run_experiment.py' or sha256(actual/'source'/relative)!=digest:
            raise ValueError('Actually accepted original lossless archiver dependency changed')
        before=(actual/'source'/relative).read_text(encoding='utf-8');after=(p/relative).read_text(encoding='utf-8')
        for entry in [",'tr08_failed_training_analysis'",",'tr09_clean_checkpoint_recovery'"]:
            after=after.replace(entry,'')
        if before!=after:raise ValueError('Controller changed beyond additional code-only audit snapshot roles')
        changes[relative]={'before':digest,'after':current,'scope':'Only code-only snapshot allowlist adds two local read-only audit roles; lossless archival branch, limits, accounting and source verification unchanged.'}
        c['execution_sources'][relative]=current
    c.update(hypothesis_id=identity_name,inspection_evidence={'path':proof.relative_to(p).as_posix(),'sha256':sha256(proof)},
        controller_snapshot_only_changes_reviewed=changes,
        primary_change='Lossless gziparchive of exact closedTR03 originalseries256-511 only; first256alreadyarchived unchanged. SameallSHA/fsync/catalog-beforeunlink/protectedsource/256readback protocol.',
        success_criteria='Onecontrolled900sCPUjob aftercurrentheavyterminal; fullall256rawandencodedSHA beforeownedunlink,all256productionreadbacks andalloriginalmodels/checkpoints/33league/fees untouched.')
    atomic_json(proposed,c)
    print({'proposal':str(proposed),'metadata_only':True,'actual_archival_executed':False,'raw_GiB':read_json(proof)['raw_bytes']/2**30,'reviewed_controller_changes':changes})


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--register',action='store_true');parser.add_argument('--finish-proposal',action='store_true');args=parser.parse_args()
    p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);policy=read_json(p/'research/autonomy/policy.json')
    old=read_json(p/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json')
    source=p/'runs'/TR03_SOURCE;identity_name='TR03_CLOSED_SECOND_256_TRAJECTORY_LOSSLESS_ARCHIVE'
    proof=p/'research/autonomy/engineering/TR03-second256-consumed-trajectory-archival-inspection-20261026.json'
    proposed=p/'configs/tr03-consumed-second256-lossless-archive.proposed.json'
    if args.finish_proposal:
        if args.register:raise ValueError('Proposal completion cannot register or execute a job')
        finish_proposal(p,proof,proposed,identity_name);return
    if not args.register:
        if proof.exists() or proposed.exists():raise ValueError('Existing exact span proposal must be recovered')
        tokens=old['trusted_execution_tokens'];sid,owner=windows_security()
        if hashlib.sha256(sid.encode()).hexdigest()!=tokens['desktop']:raise ValueError('Actual project owner identity required')
        row=s['research_stage']['hypotheses']['TR03']
        if row['status']!='completed' or row['classification']!='inconclusive':raise ValueError('Original TR03 must remain closed')
        summaries=sorted((source/'series').glob('[0-9]'*6+'.json'))[256:512];rows=[]
        if len(summaries)!=256:raise ValueError('Exact next256 original BO3 required')
        for path in summaries:
            summary=read_json(path);trajectory=owned_path(p,source/summary['trajectory_path'],tokens,owner)
            if summary['statuses']!=['DONE','DONE'] or not 0<=int(summary['policy_version'])<32 or not 256<=summary['series_id']<512:
                raise ValueError('Wrong original consumed BO3 span')
            rows.append({'target':trajectory.relative_to(Path(publication_path(p))).as_posix(),'bytes':trajectory.stat().st_size,
                'sha256':summary['trajectory_sha256'],'file_identity':identity(trajectory),
                'owner_token_sha256':hashlib.sha256(owner(trajectory).encode()).hexdigest(),'summary_sha256':sha256(path)})
        if sum(r['bytes'] for r in rows)>3*2**30:raise ValueError('Same original per-job3GiB bound applies')
        inventory={'at':utcnow(),'inspection_only':True,'metadata_only':True,'any_file_removed':False,
            'trusted_execution_tokens':tokens,'rows':rows,'protected_evidence':old['protected_evidence'],
            'source_closed_hypothesis':'TR03','raw_files':256,'raw_bytes':sum(r['bytes'] for r in rows),
            'span_inclusive':[256,511],'protected_hashes_source':{'path':'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json','sha256':sha256(p/'research/autonomy/engineering/TR03-first256-consumed-trajectory-archival-inspection-20261026.json')},
            'all256_full_SHA_verification_and_archival_actually_executed':False,
            'all_model_hashes_reverified_during_this_metadata_only_inspection':False,
            'activation_requirement':'Onlyafter currentheavyjobterminal/positivelease; original900s controlledarchiver rehashesallprotectedmodels first, then allraw+gzip+reconstructionSHA anddurable perfilecatalogbeforeownedunlink, then all256productionreadbacks. No scientificdata lost.'}
        atomic_json(proof,inventory)
        finish_proposal(p,proof,proposed,identity_name);return
    if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active heavy job first')
    validate_activation(p,policy,s);validate_no_unreconciled_remote(p,s)
    if identity_name in s['research_stage']['engineering_tasks']:raise RuntimeError('Recover original distinct secondblock task; do not create another allowance')
    c=read_json(proposed)
    if sha256(proof)!=c['inspection_evidence']['sha256']:raise ValueError('Exact proposal inventory changed')
    cp=p/'configs/tr03-consumed-second256-lossless-archive.json';atomic_json(cp,c);pr=p/f'research/autonomy/preregistrations/{identity_name}.json'
    atomic_json(pr,{'at':utcnow(),'hypothesis_id':identity_name,'research':False,'final':False,'diagnostic':False,
        'max_raw_runs':1,'maximum_attempts':1,'allowed_job_kinds':['local_cache_retirement'],'requested_wall_seconds_max':900,'config_hashes':[canonical_hash(c)]})
    s['research_stage']['engineering_tasks'][identity_name]={'status':'registered','diagnostic':False,'run_ids':[],
        'preregistration_path':pr.relative_to(p).as_posix(),'preregistration_sha256':sha256(pr)}
    validate_stage_job(p,c,policy,s,False,False)
    s.update(updated_at=utcnow(),current_phase='TR03_SECOND256_LOSSLESS_LOCAL_ARCHIVAL_REGISTERED',
        next_action='Runone900s localCPUexact256-511losslessarchive,then all256readthrough/protectedsourceverification; originalTR09source staysremoteuntil fullcoldarchive. Preserveoriginalattempts/allfees/scientificrawcount.')
    atomic_json(sp,s);print({'config':str(cp),'actual_archival_executed':False})


if __name__=='__main__':main()
