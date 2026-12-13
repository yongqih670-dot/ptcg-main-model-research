"""Compact read-only snapshot for the foreground controller."""
from pathlib import Path
import json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json
s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR15']
d=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
ep=read_json(d/'executor-progress.json');rid=s.get('active_run_id')
p=R/'runs'/rid/'progress.json' if rid else None
progress=read_json(p) if p and p.exists() else {}
remote=progress.get('remote_progress') or {}
print(json.dumps({'active_run_id':rid,'executor':ep.get('stage'),'error':ep.get('error'),
 'phase_status':phase['status'],'scientific_raw_registered':bool(phase['training_run_ids']),
 'native_acceptance':phase.get('native_GPU_acceptance'),'additional_unique':phase['actual_additional_unique'],
 'local_stage':progress.get('stage'),'remote_stage':remote.get('stage'),'remote_version':remote.get('version'),
 'remote_pending':remote.get('pending_decisions'),'remote_partial':remote.get('partial_PPO_in_progress'),
 'accounted_execution_seconds':(s.get('active_job') or {}).get('accounted_seconds')},ensure_ascii=False))
