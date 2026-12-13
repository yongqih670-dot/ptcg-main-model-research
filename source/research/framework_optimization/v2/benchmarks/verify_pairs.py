"""Supplementary read-only cold deserialization of BOTH retained points.

Separate from the frozen performance window. No artifact or source is modified.
"""
import argparse,contextlib,json,os,sys,time,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2];sys.path[:0]=[str(ROOT),str(V2/'source')]
os.environ['MKL_CBWR']='COMPATIBLE'
import psutil,torch
from fo_v2.durable import read,full_hash,HashEvidence,exclusive,atomic_json
from fo_v2.checkpoint import Checkpoints
from fo_v2.io_budget import ReadEnvelope
from pipeline import tensor_digest,guard

def pair(kind,repeat):
    owner=read(V2/'reports/pair-owner.json');mine=psutil.Process()
    if owner['phase']!='running' or owner['token']!=os.environ.get('PTCG_FO_PAIR_TOKEN') or owner['pid'] not in {p.pid for p in mine.parents()} or psutil.Process(owner['pid']).create_time()!=owner['created']:raise ValueError('Original finite pair controller missing')
    job=V2/'artifacts'/f'{kind}-{repeat}'/'job';expected=read(V2/'reports'/f'pipeline-{kind}-{repeat}.json')
    reader=ReadEnvelope(16*2**20 if kind=='candidate16' else 4*2**20,guard);points=[]
    with contextlib.ExitStack() as stack:
        if kind=='baseline4':
            from ptcg_lab.checkpoint_refs import read_index
            stack.enter_context(patch('ptcg_lab.checkpoint_refs.sha256',side_effect=reader.sha256))
            index=read_index(job,'job',1);rows=index['commits']
            def load(i):
                with reader.open(job/rows[i]['checkpoint']['path']) as stream:return torch.load(stream,map_location='cpu',weights_only=False)
        else:
            # A read-only adapter avoids Capacity/Objects constructors writing
            # bookkeeping into the sealed artifact directory.
            cp=Checkpoints(SimpleNamespace(root=job,evidence=HashEvidence(job,reader),reader=reader),'job',1);rows=cp.points
            load=lambda i:cp.restore(i)[0]
        if len(rows)!=2:raise ValueError('Two retained commits required')
        for i,row in enumerate(rows):
            guard();v=load(i)
            if tensor_digest({'model':v['model'],'optimizer':v['optimizer']})!=expected['final_model_optimizer_digest'] or tensor_digest(v['rng'])!=expected['final_RNG_digest']:raise ValueError('Retained point model/optimizer/RNG differs')
            if {k:v[k] for k in row['cursor']}!=row['cursor']:raise ValueError('Retained payload cursor differs')
            from ptcg_lab.training_checkpoint import pending_references
            pending=pending_references(v['archive_state'])
            if kind=='baseline4' and set(pending)!={r['path'] for r in row['pending']}:raise ValueError('Retained pending set differs')
            points.append(dict(generation=row['generation'],cursor=row['cursor'],model_optimizer_RNG_exact=True,full_state_digest=tensor_digest(v),pending_objects=len(pending)))
            atomic_json(V2/'reports'/f'pair-live-{kind}-{repeat}.json',dict(at=time.time(),points=len(points)))
    atomic_json(V2/'reports'/f'pair-{kind}-{repeat}.json',dict(passed=True,fresh_process=True,points=points,read_bytes=reader.total,scientific_credit=0,optimizer_steps=0,performance_window=False))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',choices=['baseline4','candidate4','candidate16']);parser.add_argument('--repeat',type=int,choices=[0,1],default=0);args=parser.parse_args()
    proc=psutil.Process();proc.cpu_affinity(proc.cpu_affinity()[-3:]);torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);torch.autograd.set_multithreading_enabled(False)
    if args.case:return pair(args.case,args.repeat)
    if not read(V2/'reports/PIPELINE_RESULT.json').get('complete'):raise ValueError('Performance round is not terminal')
    from pilot_supervisor import run
    with exclusive(V2/'pilot.lock'):
        owner=dict(pid=os.getpid(),created=proc.create_time(),token=uuid.uuid4().hex,phase='running');atomic_json(V2/'reports/pair-owner.json',owner);os.environ['PTCG_FO_PAIR_TOKEN']=owner['token']
        try:
            for kind in ('baseline4','candidate4','candidate16'):
                for repeat in (0,1):
                    label=f'pair-{kind}-{repeat}';n=1
                    seal_path=V2/'reports'/f'{label}-seal.json'
                    if seal_path.exists():
                        seal=read(seal_path)
                        for name,expected in seal['evidence'].items():
                            if full_hash(V2/name)[0]!=expected:raise ValueError('Accepted pair evidence changed')
                        if full_hash(Path(__file__))[0]!=seal['source_sha256']:raise ValueError('Cold pair code changed')
                        print(label,'reused verified successful cold proof',flush=True);continue
                    while (V2/'reports'/f'{label}-worker{n}.json').exists():n+=1
                    receipt=V2/'reports'/f'{label}-worker{n}.json'
                    r=run([sys.executable,'-B',str(Path(__file__)),'--case',kind,'--repeat',str(repeat)],cwd=ROOT,
                        console=V2/'reports'/f'{label}-worker{n}.txt',receipt=receipt,progress=V2/'reports'/f'pair-live-{kind}-{repeat}.json',stop_file=V2/'STOP')
                    if r['returncode'] or r.get('monitor_error'):raise RuntimeError('Pair acceptance failed; retain receipt')
                    evidence=[receipt,V2/'reports'/f'{label}.json',V2/'reports/accepted-cases'/f'{kind}-{repeat}.json']
                    atomic_json(seal_path,dict(source_sha256=full_hash(Path(__file__))[0],evidence={str(p.relative_to(V2)).replace('\\','/'):full_hash(p)[0] for p in evidence}))
                    print(label,read(V2/'reports'/f'{label}.json')['passed'],flush=True)
            atomic_json(V2/'reports/TWO_POINT_COLD_RESULT.json',dict(passed=True,cases=6,complete_deserialized_points=12,scientific_credit=0,performance_window=False))
        finally:
            owner['phase']='terminal';atomic_json(V2/'reports/pair-owner.json',owner)
if __name__=='__main__':main()
