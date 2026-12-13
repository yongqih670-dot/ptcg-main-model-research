"""Read existing sole-controller metadata without opening another SSH session."""
from pathlib import Path
import json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json
from ptcg_lab.archive_ack import archive_root
s=read_json(ROOT/'research/autonomy/state.json');run_id=s['engineering_scopes']['framework_efficiency_v2']['run_ids'][-1]
run=ROOT/'runs'/run_id;progress=read_json(run/'progress.json') if (run/'progress.json').exists() else {}
folder=archive_root(run/'online-archive')/run_id
acks=[read_json(p) for p in (folder/'acks').glob('*.json')]
parts=[dict(compressed_bytes=p.stat().st_size,seconds_since_last_write=time.time()-p.stat().st_mtime)
    for p in (folder/'objects').rglob('.incoming-gzip-*') if p.is_file()]
print(json.dumps(dict(run_id=run_id,local_read_only=True,stage=progress.get('stage'),
 controller_progress_age_seconds=time.time()-(run/'progress.json').stat().st_mtime if (run/'progress.json').exists() else None,
 controller_observation_at=progress.get('at'),active_run_id=s.get('active_run_id'),
 durable_unique_ACKs=len(acks),raw_covered_bytes=sum(r['bytes'] for r in acks),local_receiver_inflight=parts,
 storage_capacity=progress.get('storage_capacity'),scientific_status=s['status'],
 TR12_stopped=s['forward_phases']['TR12']['no_further_training'],
 scientific_unique_decisions=s.get('actual_project_unique_PPO_trained_decisions'),
 scientific_PPO_updates=s.get('actual_project_PPO_updates'),research_runs=s['budget_used']['executed_research_experiments'])))
