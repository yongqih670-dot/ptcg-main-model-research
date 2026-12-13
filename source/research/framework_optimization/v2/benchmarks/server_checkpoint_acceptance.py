"""A payload for the sole controller's future admitted engineering route.

Does not SSH, register jobs, modify policy, or issue a launch. The current
production dispatcher does not admit it. A raw invocation is rejected.
"""
import argparse,copy,json,os,sys,time
from pathlib import Path
V2=Path(__file__).resolve().parents[1];sys.path.insert(0,str(V2/'source'))
from fo_v2.durable import Capacity,Objects,full_hash,atomic_json,safe,read
from fo_v2.bridge import DriverCheckpoints
from fo_v2.io_budget import ReadEnvelope
from fo_v2.transactional import TransactionalObjects

class ProjectCapacity(Capacity):
    def _scan(self):
        from ptcg_lab.server_workspace import logical_bytes
        return logical_bytes(self.root)  # includes link entries without following .venv links
    def _persist(self):
        atomic_json(self.root/'framework-v2-capacity.json',dict(schema=2,used=self.used,reservations=self.reservations,
            retained=self.retained,hard=self.hard,metadata_reserve=self.metadata,external_reserve=self.external))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--ticket',type=Path,required=True);args=parser.parse_args();t=read(args.ticket)
    if sys.platform!='linux':raise RuntimeError('Controlled Linux server payload only')
    from ptcg_lab.server_workspace import owned_root,inside,logical_bytes
    from ptcg_lab.storage_profile import load
    root=owned_root(t['project_root'],t['project_id'])
    if root!=Path('/srv/storage2/project_user/ptcg-hybrid-v3'):raise ValueError('Original HDD2 writable root required')
    job=inside(root,t['job_directory'])
    if (os.environ.get('PTCG_JOB_RUN_ID'),os.environ.get('PTCG_JOB_LEASE_EPOCH'))!=(t['run_id'],str(t['lease_epoch'])):raise ValueError('Runner job/epoch differs')
    if job.name!=t['run_id'] or t.get('framework_v2_approved') is not True:raise ValueError('Sole controller admission missing')
    manifest_path=job/'training-manifest.raw.json'
    if full_hash(manifest_path)[0]!=t['manifest_sha256']:raise ValueError('Controlled input manifest changed')
    manifest=read(manifest_path);spec=manifest.get('framework_v2_acceptance')
    if not spec or spec.get('engineering_only') is not True or spec.get('kind')!='checkpoint_difference':raise ValueError('Exact zero-science payload not registered')
    if spec['write_read_MiB_per_second']!=4:raise ValueError('First server gate retains original I/O rate; rate increase needs separate host acceptance')
    profile=load(root)
    if profile is None:raise ValueError('Verified current storage profile missing')
    fixture=inside(root,spec['full_parent_path'])
    if fixture.stat().st_size!=spec['full_parent_bytes']:raise ValueError('Full parent size differs')
    # The existing guardian must bind its actual cgroup resource evidence.
    from ptcg_lab.staged_environment import kernel_snapshot
    kernel=kernel_snapshot(t);quota,period=kernel['cpu.max'].split()
    if quota=='max' or int(quota)/int(period)>3 or int(kernel['memory.max'])>32*2**30:raise ValueError('Original shared CPU/memory scope not established')
    output=inside(root,job/'framework-v2-storage');output.mkdir(mode=0o700,exist_ok=True)
    def guard():
        if (job/'manual-training-control.json').exists():
            command=read(job/'manual-training-control.json')
            if (command.get('run_id'),command.get('lease_epoch'))!=(t['run_id'],t['lease_epoch']):raise ValueError('Foreign control request')
            if command.get('command')=='stop':raise InterruptedError('User stop')
        if time.time()>=float(os.environ['PTCG_JOB_DEADLINE_UNIX']):raise TimeoutError('This finite engineering ticket ended')
    retained=sum(logical_bytes(owned_root(p,t['project_id'])) for p in profile['retained_roots'])
    capacity=ProjectCapacity(root,profile['hard_max_bytes'],retained_bytes=retained,external_reserve=spec['external_writer_reservation_bytes'])
    reader=ReadEnvelope(4*2**20,guard);objects=TransactionalObjects(output,capacity,stop=guard,rate=4*2**20,reader=reader)
    import torch
    torch.set_num_threads(2)
    if os.environ.get('CUDA_VISIBLE_DEVICES')!='' or torch.cuda.device_count()!=0:raise ValueError('First v2 acceptance is CPU-only')
    if reader.sha256(fixture)!=spec['full_parent_sha256']:raise ValueError('Full parent digest differs')
    with reader.open(fixture) as stream:value=torch.load(stream,map_location='cpu',weights_only=False)
    if not {'model','optimizer','rng','version','trained_decisions','next_series_id'}<=set(value):raise ValueError('Full state incomplete')
    if {k:value[k] for k in spec['parent_cursor']}!=spec['parent_cursor']:raise ValueError('Actual full parent cursor differs')
    if value.get('archive_state'):
        from ptcg_lab.training_checkpoint import pending_references
        required=set(pending_references(value['archive_state']))
        origin=spec['origin_prefix_reference']
        if origin['sha256']!=value['archive_origin_prefix_sha256']:raise ValueError('Original prefix identity differs')
        required.update([origin['canonical_path'],'league.json'])
        if not required<={r['canonical_path'] for r in spec['required_references']}:raise ValueError('Complete prefix/league/pending set missing')
    league_ref=next((r for r in spec['required_references'] if r['canonical_path']=='league.json'),None)
    if league_ref is None:raise ValueError('Full original league metadata required')
    league=read(inside(root,league_ref['source_path']))
    references={r['canonical_path']:r for r in spec['required_references']}
    for snapshot in league['snapshots']:
        if snapshot['path'] not in references or references[snapshot['path']]['sha256']!=snapshot['sha256']:raise ValueError('League snapshot recovery object missing')
    value['league']=league
    driver=DriverCheckpoints(objects,t['run_id'],t['lease_epoch']);started=time.monotonic();events=[]
    try:
        references=spec['required_references'];paths=[]
        for ref in references:
            source=inside(root,ref['source_path']);driver.stage(ref['canonical_path'],source,ref['sha256'],ref['bytes']);paths.append(ref['canonical_path'])
        for _ in range(3):
            guard();events.append(driver.save(value,paths))
        from ptcg_lab.bounded_checkpoint_audit import exact_state
        for which in (0,1):
            restored,_=driver.restore(which);exact_state(value,restored)
        atomic_json(job/'framework-v2-result.json',dict(complete=True,engineering_only=True,optimizer_steps=0,
            scientific_decisions=0,seconds=time.monotonic()-started,full_state_exact=True,two_points_restored=True,
            events=events,objects=objects.stats,hash_bytes=objects.evidence.bytes_read,read_bytes=reader.total,
            capacity_scans=capacity.scans,retained_HDD1_bytes=retained,native_end_to_end_acceptance=False))
    finally:objects.close()
if __name__=='__main__':main()
