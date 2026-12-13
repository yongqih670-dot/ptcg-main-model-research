"""Charge immutable pending controller-support receipts after the original raw closes."""
from pathlib import Path
import argparse
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',required=True)
    args=parser.parse_args()
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):
        raise ValueError('Only after the original sole task is terminal')
    phase=state['forward_phases']['PB1']
    if args.run not in phase['training_run_ids']:
        raise ValueError('This support accountant is restricted to original PB1 scientific training raws')
    run=ROOT/'runs'/args.run
    output=run/'CONTROLLER_PENDING_SUPPORT_CPU_CHARGED.json'
    if output.exists():
        raise FileExistsError('A pending support set can be charged only once')
    receipts=[]
    for path in [*sorted(run.glob('LIVE_OWNED_READONLY_*.json')),
                 *sorted(run.glob('PENDING_CONTROLLER_*CPU.json'))]:
        row=read_json(path)
        if (row.get('source_run_id')!=run.name
                or not row.get('accounting_pending_until_active_original_raw_closes')
                or type(row.get('CPU_seconds')) not in (float,int) or row['CPU_seconds']<0):
            raise ValueError('Pending identity/accounting receipt differs')
        receipts.append({'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path),
                         'CPU_seconds':row['CPU_seconds']})
    if not receipts:
        raise ValueError('No actual pending receipts to charge')
    cost=sum(row['CPU_seconds'] for row in receipts)
    atomic_json(output,{'at':utcnow(),'source_run_id':run.name,'CPU_seconds':cost,
        'actual_immutable_receipts':receipts,'original_receipts_preserved':True,
        'raw_added':0,'GPU_seconds':0,'scientific_credit':0})
    phase['support_CPU_receipts'].append({'path':output.relative_to(ROOT).as_posix(),'sha256':sha256(output)})
    phase['CPU_seconds_charged']+=cost
    state['budget_used']['cpu_job_wall_hours']+=cost/3600
    state.update(updated_at=utcnow(),last_completed_action='Original raw closed; pending readonly/preparation CPU support charged without changing its original fees')
    atomic_json(state_path,state)
    print({'CPU_seconds_charged':cost,'receipt_count':len(receipts),'new_raw':0})


if __name__=='__main__':main()
