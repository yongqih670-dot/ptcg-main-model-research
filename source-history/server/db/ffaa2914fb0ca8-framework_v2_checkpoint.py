"""Controller-derived zero-update HDD2 recovery acceptance, warm and cold."""
import argparse,json,os,sys,time
from pathlib import Path
from types import SimpleNamespace
from .fo_v2.durable import Capacity,HashEvidence,atomic_json,read
from .fo_v2.bridge import DriverCheckpoints
from .fo_v2.io_budget import ReadEnvelope
from .fo_v2.transactional import TransactionalObjects

class ProjectCapacity(Capacity):
    def _scan(self):
        from ptcg_lab.server_workspace import logical_bytes
        return logical_bytes(self.root)
    def _persist(self):
        atomic_json(self.root/'framework-v2-capacity.json',dict(schema=2,used=self.used,
            reservations=self.reservations,retained=self.retained,hard=self.hard,
            metadata_reserve=self.metadata,external_reserve=self.external))

def main():
    began=time.monotonic();p=argparse.ArgumentParser();p.add_argument('--ticket',type=Path,required=True)
    p.add_argument('--fresh',action='store_true');a=p.parse_args();t=read(a.ticket)
    if sys.platform!='linux':raise RuntimeError('Controlled Linux CPU acceptance only')
    from ptcg_lab.server_workspace import owned_root,inside,logical_bytes
    from ptcg_lab.storage_profile import load
    from ptcg_lab.staged_environment import kernel_snapshot
    root=owned_root(t['project_root'],t['project_id']);job=inside(root,t['job_directory'])
    if str(root)!='/srv/storage2/project_user/ptcg-hybrid-v3':raise ValueError('HDD2 root differs')
    if (os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH'))!=(t['run_id'],str(t['lease_epoch'])):raise ValueError('Job/lease differs')
    if job.name!=t['run_id'] or t.get('framework_v2_approved') is not True:raise ValueError('Controller approval absent')
    import hashlib
    raw=(job/'training-manifest.raw.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=t['manifest_sha256']:raise ValueError('Manifest changed')
    manifest=json.loads(raw);spec=manifest.get('framework_v2_acceptance',{})
    if (spec.get('engineering_only'),spec.get('kind'),spec.get('write_read_MiB_per_second'))!=(True,'checkpoint_difference',4):raise ValueError('Exact zero-update scope differs')
    profile=load(root)
    if profile is None:raise ValueError('Actual storage profile absent')
    kernel=kernel_snapshot(t);quota,period=kernel['cpu.max'].split()
    if quota=='max' or int(quota)/int(period)>3 or int(kernel['memory.max'])>32*2**30:raise ValueError('Shared resource envelope differs')
    def guard():
        path=job/'manual-training-control.json'
        if path.exists():
            control=read(path)
            if (control.get('run_id'),control.get('lease_epoch'))!=(t['run_id'],t['lease_epoch']):raise ValueError('Foreign user control')
            if control.get('command')=='stop':raise InterruptedError('User stop')
        if time.time()>=float(os.environ['PTCG_JOB_DEADLINE_UNIX']):raise TimeoutError('Finite acceptance window ended')
    def progress(stage,**extra):
        atomic_json(job/'framework-v2-progress.json',dict(at_unix=time.time(),stage=stage,
            fresh_process=a.fresh,elapsed_seconds=time.monotonic()-began,**extra))
    reader=ReadEnvelope(4*2**20,guard);progress('loading_full_parent')
    fixture=inside(root,spec['full_parent_path'])
    if fixture.stat().st_size!=spec['full_parent_bytes'] or reader.sha256(fixture)!=spec['full_parent_sha256']:raise ValueError('Full parent bytes differ')
    import torch
    torch.set_num_threads(2);torch.set_num_interop_threads(1)
    if os.environ.get('CUDA_VISIBLE_DEVICES')!='' or torch.cuda.device_count()!=0:raise ValueError('GPU must be hidden')
    with reader.open(fixture) as stream:value=torch.load(stream,map_location='cpu',weights_only=False)
    if not {'model','optimizer','rng','version','trained_decisions','next_series_id'}<=set(value):raise ValueError('Parent state incomplete')
    if {k:value[k] for k in spec['parent_cursor']}!=spec['parent_cursor']:raise ValueError('Parent cursor differs')
    from ptcg_lab.training_checkpoint import pending_references
    origin=spec['origin_prefix_reference']
    if origin['sha256']!=value['archive_origin_prefix_sha256']:raise ValueError('Original prefix differs')
    required=set(pending_references(value['archive_state']))|{origin['canonical_path'],'league.json'}
    refs=spec['required_references'];mapping={r['canonical_path']:r for r in refs}
    if not required<=set(mapping):raise ValueError('Full prefix/league/pending references absent')
    league_ref=mapping['league.json'];league_path=inside(root,league_ref['source_path'])
    if reader.sha256(league_path)!=league_ref['sha256']:raise ValueError('League metadata differs')
    value['league']=read(league_path)
    for item in value['league']['snapshots']:
        if item['path'] not in mapping or mapping[item['path']]['sha256']!=item['sha256']:raise ValueError('League object missing')
    output=inside(root,job/'framework-v2-storage');events=[];capacity=None
    prepared=time.monotonic()-began
    if a.fresh:
        if not output.is_dir():raise ValueError('Warm recovery objects absent')
        objects=SimpleNamespace(root=output,evidence=HashEvidence(output,reader),reader=reader,stop=guard)
    else:
        if output.exists():raise ValueError('Retain existing attempt; do not overwrite')
        output.mkdir(mode=0o700)
        progress('scanning_current_project')
        retained=sum(logical_bytes(owned_root(x,t['project_id'])) for x in profile['retained_roots'])
        capacity=ProjectCapacity(root,profile['hard_max_bytes'],retained_bytes=retained,
            external_reserve=spec['external_writer_reservation_bytes'])
        objects=TransactionalObjects(output,capacity,stop=guard,rate=4*2**20,reader=reader)
    driver=DriverCheckpoints(objects,t['run_id'],t['lease_epoch']);points=[]
    from ptcg_lab.bounded_checkpoint_audit import exact_state
    try:
        if not a.fresh:
            for index,ref in enumerate(refs):
                progress('staging_reference',reference_index=index,reference=ref['canonical_path'])
                driver.stage(ref['canonical_path'],inside(root,ref['source_path']),ref['sha256'],ref['bytes'])
            for index in range(3):
                progress('committing',commit=index+1);events.append(driver.save(value,list(mapping)))
        for which in (0,1):
            progress('restoring_point',point=which)
            restored,point=driver.restore(which);exact_state(value,restored)
            for ref in refs:
                if reader.sha256(output/ref['canonical_path'])!=ref['sha256']:raise ValueError('Canonical restored bytes differ')
            points.append({'generation':point['generation'],'full_state_exact':True,'canonical_references_exact':True})
        pending=0
        for row in value['archive_state']['live_expected']:
            summary=read(output/f"series/{row['series_id']:06d}.json")
            with reader.open(output/row['trajectory_path']) as stream:tape=torch.load(stream,map_location='cpu',weights_only=False)
            if summary['statuses']!=['DONE','DONE'] or len(tape['decisions'])!=summary['learner_decisions']:raise ValueError('Complete pending BO3 differs')
            pending+=len(tape['decisions'])
        if pending!=104 or len(value['league']['snapshots'])!=12 or len(refs)!=16:raise ValueError('Frozen complete-tail fixture differs')
        report=dict(complete=True,engineering_only=True,optimizer_steps=0,scientific_decisions=0,
            fresh_process=a.fresh,seconds=time.monotonic()-began,prepare_seconds=prepared,
            full_state_exact=True,two_points_restored=True,points=points,events=events,
            pending_decisions=pending,league_snapshots=len(value['league']['snapshots']),
            reference_count=len(refs),canonical_references_full_hash_verified=True,
            parent_sha256=spec['full_parent_sha256'],parent_cursor=spec['parent_cursor'],
            read_bytes=reader.total,hash_bytes=objects.evidence.bytes_read,
            objects=getattr(objects,'stats',None),capacity_scans=capacity.scans if capacity else 0,
            retained_HDD1_bytes=capacity.retained if capacity else None,
            IO_MiB_per_second=4,native_end_to_end_acceptance=False,
            numeric_forward_reference_reused_unchanged=True)
        atomic_json(job/('framework-v2-fresh-result.json' if a.fresh else 'framework-v2-result.json'),report)
        progress('complete',retained_generations=[x['generation'] for x in points])
    finally:
        if not a.fresh:objects.close()
if __name__=='__main__':main()
