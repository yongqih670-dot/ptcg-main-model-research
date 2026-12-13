"""Preserve one raw reservation; move support events out of the legacy crash schema."""
from pathlib import Path
import ast
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030';dest=D/'disconnect-recovery'
sp=ROOT/'research/autonomy/state.json';s=read_json(sp);p=s['forward_phases']['TR13'];rid=p['training_run_ids'][-1]
assert rid=='20261030T142634Z_tr13-volume-segment-004_53eca8'
assert not s.get('active_job') and not s.get('active_run_id') and not (D/'executor.lock').exists()
assert not (ROOT/'runs'/rid/'attempts.json').exists() and not (ROOT/'runs'/rid/'remote-job.json').exists()
before=dest/'state.before-support-schema-fix.json';assert not before.exists();before.write_bytes(sp.read_bytes())
events=[e for e in s.get('recovery_accounting',[]) if 'previous' not in e]
assert {e['event'] for e in events}=={'same_registered_recovery_audit_tail_postflight','owned_signal_group_postflight'}
s['recovery_accounting']=[e for e in s['recovery_accounting'] if 'previous' in e]
s.setdefault('recovery_support_accounting',[]).extend(events)
atomic_json(sp,s)
for name in ['detached-executor.stdout.log','detached-executor.stderr.log','detached-executor-identity.json']:
    path=dest/name;path.rename(dest/(name+'.first-preserved'))
old=D/'executor-source-manifest.json';backup=dest/'executor-source-manifest.before-reserved-resume.json';backup.write_bytes(old.read_bytes())
files=sorted((ROOT/'ptcg_lab').rglob('*.py'))+[ROOT/'scripts/run_experiment.py',ROOT/'scripts/execute_TR13.py',ROOT/'scripts/TR13_detached_executor.py']
for f in files:ast.parse(f.read_text(encoding='utf-8-sig'))
atomic_json(old,{'at':utcnow(),'purpose':'Resume the same final reserved TR13 raw after zero-attempt local ledger-schema preflight failure',
    'files':{f.relative_to(ROOT).as_posix():sha256(f) for f in files}})
from scripts.run_experiment import hypothesis_seconds
value=hypothesis_seconds(read_json(ROOT/'runs'/rid/'config.json'),s)
atomic_json(dest/'RESERVED_PREFLIGHT_REPAIR.json',{'at':utcnow(),'run_id':rid,'actual_attempts':0,'remote_job_created':False,
    'raw_reservation_retained':True,'raw_counts_or_charges_reset':False,'cause':'Support CPU events were incorrectly appended to the legacy crash-only recovery_accounting list; hypothesis budget scan required previous field.',
    'fix':'Move intact support events to recovery_support_accounting; amounts remain already booked exactly once.',
    'hypothesis_seconds_validated':value,'old_state':{'path':before.relative_to(ROOT).as_posix(),'sha256':sha256(before)},
    'next_action':'Resume this exact registered raw with its first attempt, latest v20+4146 state and unchanged constraints.'})
print({'same_raw':rid,'attempts':0,'hypothesis_seconds':value,'moved_support_events':len(events)})
