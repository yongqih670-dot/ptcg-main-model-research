"""Reuse accepted full hashes; read-only current server presence/terminal checks."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16']
assert s['status']=='stopped_by_user' and p['user_stop'] and not s.get('active_run_id') and not s.get('active_job')
parent=p['latest_full_state_source'];failed=p['training_run_ids'][-1]
proof=read_json(ROOT/p['latest_full_state_audit']['path'])
params={'parent':parent,'failed':failed,'source_index_sha256':proof['source_v2_index_sha256'],
 'parent_identity':read_json(ROOT/'runs'/parent/'remote-job.json')['identity'],
 'failed_identity':read_json(ROOT/'runs'/failed/'remote-job.json')['identity']}
code=r'''
from pathlib import Path
import json,os,subprocess,hashlib
p=json.loads(PARAMS);root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
out={'services':{},'parent_reference_presence_checks':0,'reuse_complete_hash_proof':True,'no_new_hash_of_unchanged_full_data':True}
for name in ['parent','failed']:
 j=root/'jobs'/p[name];assert j.resolve()==j and j.stat().st_uid==1005
 ident=json.loads((j/'identity.json').read_text());assert ident==p[name+'_identity']
 props=dict(line.split('=',1) for line in subprocess.run(['systemctl','--user','show',ident['unit'],
  '--property=LoadState,ActiveState,SubState,ControlGroup,InvocationID,ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines() if '=' in line)
 if props['LoadState']=='not-found':
  sys_path=str(j/'control');import sys,time;sys.path.insert(0,sys_path)
  from ptcg_lab.terminal_journal import read_journal,journal_terminal
  journal_terminal(read_journal(ident),ident,1005,time.time())
 else:
  assert props['InvocationID']==ident['invocation_id'] and props['ExecMainStartTimestampMonotonic']==ident['start_monotonic']
 assert props['ActiveState'] in ('failed','inactive') or props['ActiveState']=='active' and props['SubState']=='exited'
 assert not props['ControlGroup'];out['services'][name]={'run_id':p[name],'identity':ident,'properties':props}
 if name=='parent':
  indexraw=(j/'recovery-v2.json').read_bytes();assert hashlib.sha256(indexraw).hexdigest()==p['source_index_sha256']
  index=json.loads(indexraw);assert len(index['points'])==2
  assert index['points'][-1]['cursor']=={'next_series_id':4898,'trained_decisions':855227,'version':107}
  refs={r['path']:r for point in index['points'] for r in [point['model']['object'],point['tail'],*point['references'],point['manifest']]}
  for name,ref in refs.items():
   path=j/name;assert path.resolve()==path and path.is_file() and path.stat().st_uid==1005 and path.stat().st_size==ref['bytes']
  out['parent_reference_presence_checks']=len(refs);out['parent_generations']=[x['generation'] for x in index['points']]
  out['parent_index_sha256']=hashlib.sha256(indexraw).hexdigest()
 else:
  out['failed_new_science_absent']={'progress_missing':not (j/'progress.json').exists(),
    'inflight_missing':not (j/'inflight.json').exists(),
    'new_series_summaries':len([f for f in (j/'series').glob('[0-9]'*6+'.json') if int(f.stem)>=4898])}
  assert out['failed_new_science_absent']=={'progress_missing':True,'inflight_missing':True,'new_series_summaries':0}
print(json.dumps(out))
'''.replace('PARAMS',repr(json.dumps(params)))
cfg=read_json(ROOT/'runs'/failed/'config.json')
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=60)
if x.returncode:raise RuntimeError(x.stderr[-1600:])
v=json.loads(x.stdout);v.update(at=utcnow(),accepted_parent_complete_hash_evidence=p['latest_full_state_audit'],
 accepted_local_complete_archive_catalog=p['latest_archive_catalog'])
assert sha256(ROOT/p['latest_archive_catalog']['path'])==p['latest_archive_catalog']['sha256']
d=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/cadence-recovery-20261104'
path=d/'FINAL_SERVER_PRESENCE_AND_TERMINAL.json';assert not path.exists();atomic_json(path,v)
print(json.dumps({'receipt_sha256':sha256(path),'parent_generations':v['parent_generations'],
 'reused_full_hash_proof_and_present_references':v['parent_reference_presence_checks'],
 'failed_new_science_absent':v['failed_new_science_absent'],'services_terminal':True},ensure_ascii=False))
