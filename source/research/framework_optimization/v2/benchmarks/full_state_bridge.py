"""Actual accepted full-tail CPU fixture, separate from timing comparisons.

Stages original league/prefix/pending references into one new owned namespace;
no optimization, sampling, source mutation or server connection.
"""
import argparse,copy,gzip,hashlib,io,json,os,sys,time,uuid
from pathlib import Path
from types import SimpleNamespace
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2];sys.path[:0]=[str(ROOT),str(V2/'source')]
import psutil,torch
from fo_v2.durable import Capacity,HashEvidence,read,atomic_json,exclusive,full_hash
from fo_v2.transactional import TransactionalObjects
from fo_v2.bridge import DriverCheckpoints
from fo_v2.io_budget import ReadEnvelope
from pipeline import guard
JOB=V2/'artifacts/full-state-bridge/job'

class LocalProjectCapacity(Capacity):
    def _scan(self):
        from ptcg_lab.server_workspace import logical_bytes
        return logical_bytes(self.root)
    def _persist(self):atomic_json(V2/'reports/full-bridge-capacity.json',dict(used=self.used,reservations=self.reservations,hard=self.hard,external=self.external))

def load_input(reader,spec):
    directory=ROOT/'runs/20261028T110225Z_tr12-full-tail-GPU-acceptance_f85b47';archive=directory/'online-archive';run=directory.name
    ack=next(read(p) for p in (archive/run/'acks').glob('*.json') if read(p)['sha256']==spec['full_parent_sha256'])
    from ptcg_lab.archive_ack import validate_ack
    validate_ack(ack,ack['run_id'],ack['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
    source=archive/ack['archive_relative']
    if reader.sha256(source)!=ack['storage']['sha256']:raise ValueError('Encoded accepted parent changed')
    with reader.open(source) as encoded,gzip.GzipFile(fileobj=encoded,mode='rb') as stream:raw=stream.read(ack['bytes']+1)
    if len(raw)!=ack['bytes'] or hashlib.sha256(raw).hexdigest()!=spec['full_parent_sha256']:raise ValueError('Actual full parent bytes changed')
    value=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)
    league=next(r for r in spec['required_references'] if r['canonical_path']=='league.json')
    if 'local_proof_path' not in league:raise ValueError('Original league metadata needs local proof')
    path=ROOT/league['local_proof_path']
    if reader.sha256(path)!=league['sha256']:raise ValueError('Actual league metadata differs')
    value['league']=read(path)
    if {k:value[k] for k in spec['parent_cursor']}!=spec['parent_cursor']:raise ValueError('Actual complete tail cursor differs')
    return value

def worker(cold):
    owner=read(V2/'reports/full-bridge-owner.json');mine=psutil.Process()
    if owner['phase']!='running' or owner['token']!=os.environ.get('PTCG_FO_FULL_BRIDGE_TOKEN') or owner['pid'] not in {p.pid for p in mine.parents()} or psutil.Process(owner['pid']).create_time()!=owner['created']:raise ValueError('Original finite bridge controller missing')
    guard();spec=read(V2/'reports/server-job-config.draft.json')['framework_v2_acceptance'];reader=ReadEnvelope(16*2**20,guard);value=load_input(reader,spec)
    from ptcg_lab.bounded_checkpoint_audit import exact_state
    started=time.monotonic()
    if cold:
        objects=SimpleNamespace(root=JOB,evidence=HashEvidence(JOB,reader),reader=reader,stop=guard)
    else:
        if JOB.exists():raise ValueError('Retain existing full bridge fixture; no overwrite')
        JOB.mkdir(parents=True);capacity=LocalProjectCapacity(ROOT,120*2**30,external_reserve=64*2**20)
        objects=TransactionalObjects(JOB,capacity,stop=guard,rate=16*2**20,reader=reader)
    try:
        driver=DriverCheckpoints(objects,'full-state-bridge',1)
        if not cold:
            for ref in spec['required_references']:
                if 'local_proof_path' not in ref:raise ValueError('Full local bridge fixture requires existing raw proof; resolve from complete original ACK before this test')
                driver.stage(ref['canonical_path'],ROOT/ref['local_proof_path'],ref['sha256'],ref['bytes'])
                atomic_json(V2/'reports/full-bridge-live.json',dict(stage='staging_actual_references',reference=ref['canonical_path'],at=time.time()))
            paths=[r['canonical_path'] for r in spec['required_references']]
            for _ in range(3):driver.save(value,paths)
        points=[]
        for which in (0,1):
            guard();restored,point=driver.restore(which);exact_state(value,restored)
            for ref in spec['required_references']:
                if reader.sha256(JOB/ref['canonical_path'])!=ref['sha256']:raise ValueError('Canonical recovery reference differs')
            points.append(point['generation']);atomic_json(V2/'reports/full-bridge-live.json',dict(stage='cold_full_restore' if cold else 'warm_full_restore',points=len(points),at=time.time()))
        pending_decisions=0
        for row in value['archive_state']['live_expected']:
            summary=read(JOB/f"series/{row['series_id']:06d}.json")
            with reader.open(JOB/row['trajectory_path']) as stream:tape=torch.load(stream,map_location='cpu',weights_only=False)
            if summary['statuses']!=['DONE','DONE'] or len(tape['decisions'])!=summary['learner_decisions']:raise ValueError('Full pending trajectory/complete summary count differs')
            pending_decisions+=len(tape['decisions'])
        if pending_decisions!=104:raise ValueError('Frozen full-tail fixture changed')
        atomic_json(V2/'reports'/('FULL_BRIDGE_COLD.json' if cold else 'FULL_BRIDGE_WARM.json'),dict(passed=True,fresh_process=cold,
            parent_sha256=spec['full_parent_sha256'],cursor=spec['parent_cursor'],reference_count=len(spec['required_references']),
            reference_bytes=sum(r['bytes'] for r in spec['required_references']),pending_complete_BO3=len(value['archive_state']['live_expected']),pending_decisions=pending_decisions,
            league_snapshot_count=len(value['league']['snapshots']),retained_generations=points,full_exact_model_optimizer_all_RNG_sampler_cursor_league_tail=True,
            canonical_references_full_hash_verified=True,seconds=time.monotonic()-started,read_bytes=reader.total,
            local_functional_fixture_rate_MiB=16,server_IO_acceptance=False,native_stepping=False,optimizer_steps=0,scientific_decisions=0))
    finally:
        if not cold:objects.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--warm',action='store_true');parser.add_argument('--cold',action='store_true');args=parser.parse_args()
    proc=psutil.Process();proc.cpu_affinity(proc.cpu_affinity()[-3:]);torch.set_num_threads(2);torch.set_num_interop_threads(1)
    if args.warm or args.cold:return worker(args.cold)
    if not read(V2/'reports/PIPELINE_RESULT.json').get('complete'):raise ValueError('Fixed comparison still active')
    from pilot_supervisor import run
    with exclusive(V2/'pilot.lock'):
        owner=dict(pid=os.getpid(),created=proc.create_time(),phase='running',token=uuid.uuid4().hex);atomic_json(V2/'reports/full-bridge-owner.json',owner);os.environ['PTCG_FO_FULL_BRIDGE_TOKEN']=owner['token']
        try:
            for mode in ('warm','cold'):
                report=run([sys.executable,'-B',str(Path(__file__)),'--'+mode],cwd=ROOT,console=V2/'reports'/f'full-bridge-{mode}-worker.txt',
                    receipt=V2/'reports'/f'full-bridge-{mode}-worker.json',progress=V2/'reports/full-bridge-live.json',stop_file=V2/'STOP')
                if report['returncode'] or report.get('monitor_error'):raise RuntimeError('Actual full bridge acceptance failed; preserve fixture and diagnose')
        finally:
            owner['phase']='terminal';atomic_json(V2/'reports/full-bridge-owner.json',owner)
if __name__=='__main__':main()
