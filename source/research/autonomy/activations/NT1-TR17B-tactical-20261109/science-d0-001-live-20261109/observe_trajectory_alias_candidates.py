"""Read-only census of apparent duplicate consumed trajectories; never dedupes."""
from pathlib import Path
import sys
R=Path(r'D:/project');p=R/'scripts/inspect_NT1_job.py';s=p.read_text(encoding='utf-8')
extra=r'''
import re,stat,time,shutil
from ptcg_lab.archive_ack import validate_ack
idx=json.loads((j/'recovery-v2.json').read_bytes())
assert idx['run_id']==P['run'] and idx['epoch']==P['lease']['lease_epoch'] and len(idx['points'])==2
minimum_version=min(point['model']['version'] for point in idx['points'])
protected=set()
for point in idx['points']:
 protected.update(ref['path'] for ref in [point['model']['object'],point['tail'],point['manifest'],*point['references']])
frozen=j/'NT1-frozen-start-index.json'
if frozen.exists():
 for point in json.loads(frozen.read_bytes())['points']:
  protected.update(ref['path'] for ref in [point['model']['object'],point['tail'],point['manifest'],*point['references']])
queued={}
for q in sorted((j/'archive-outbox').glob('[0-9]'*8+'.json')):
 row=json.loads(q.read_bytes());assert row['run_id']==P['run'] and row['lease_epoch']==idx['epoch'];queued[row['object']]=row
def identity(path):
 st=path.lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==1005 and not path.is_symlink()
 return st,[st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_uid]
def acked(row):
 a=j/'archive-acks'/f"{row['sequence']:08d}.json"
 if not a.exists():return False
 validate_ack(json.loads(a.read_bytes()),P['run'],idx['epoch'],row['object'],row['sha256'],row['bytes'],row['sequence']);return True
rows=[];skipped={};sampled=0;series_count=0
for path in sorted((j/'series').glob('[0-9]'*6+'.json')):
 summary=json.loads(path.read_bytes());assert summary['statuses']==['DONE','DONE'] and summary['series_id']==int(path.stem)
 sampled+=summary['learner_decisions'];series_count+=1
 raw=summary['trajectory_path'];digest=summary['trajectory_sha256'];obj='objects/data-'+digest+'.bin'
 assert re.fullmatch(r'rollouts/v[0-9]{4,}-s[0-9]{6,}\.pt',raw) and re.fullmatch('[0-9a-f]{64}',digest)
 reason=None
 if int(summary['policy_version'])>=minimum_version:reason='current_or_recovery_policy_version'
 elif raw in protected or obj in protected:reason='retained_recovery_or_frozen_origin_reference'
 elif raw not in queued or obj not in queued:reason='both_original_and_canonical_outbox_rows_required'
 elif not (j/raw).exists() or not (j/obj).exists():reason='both_original_paths_required'
 if reason:skipped[reason]=skipped.get(reason,0)+1;continue
 a,ai=identity(j/raw);b,bi=identity(j/obj);qa=queued[raw];qb=queued[obj]
 if (qa['sha256'],qb['sha256'],qa['bytes'],qb['bytes'])!=(digest,digest,a.st_size,b.st_size):raise ValueError('Immutable duplicate metadata digest/size differs')
 if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):
  skipped['already_same_inode']=skipped.get('already_same_inode',0)+1;continue
 if ai!=qa['file_identity'] or bi!=qb['file_identity']:raise ValueError('Original immutable source identity changed')
 if a.st_size!=b.st_size or a.st_dev!=b.st_dev:raise ValueError('Different filesystem or source size')
 if not acked(qa) or not acked(qb):
  skipped['both_full_original_ACKs_required']=skipped.get('both_full_original_ACKs_required',0)+1;continue
 rows.append({'series_id':summary['series_id'],'policy_version':int(summary['policy_version']),
  'complete_learner_decisions':summary['learner_decisions'],'original':raw,'canonical':obj,'sha256':digest,'bytes':a.st_size,
  'original_identity':ai,'canonical_identity':bi,'original_nlink':a.st_nlink,'canonical_nlink':b.st_nlink,
  'potential_freed_allocated_bytes_if_single_link':a.st_blocks*512 if a.st_nlink==1 else 0,
  'original_ACK_sequence':qa['sequence'],'canonical_ACK_sequence':qb['sequence']})
result['trajectory_alias_census']={'at_unix':time.time(),'complete_BO3_summaries_observed':series_count,
 'sampled_learner_decisions_observed':sampled,'minimum_retained_recovery_policy_version':minimum_version,
 'retained_recovery_generations':[point['generation'] for point in idx['points']],
 'candidate_pairs':rows,'skipped_series':skipped,
 'potential_allocated_bytes_recoverable':sum(row['potential_freed_allocated_bytes_if_single_link'] for row in rows),
 'physical_free_bytes':shutil.disk_usage(r).free,
 'evidence_scope':'Read-only immutable digest/identity/ACK metadata census. Fresh full hashes, terminal service/empty cgroup, no job locks, registered CPU difference acceptance and a durable alias ledger are mandatory before any replacement.',
 'source_files_mutated':0,'new_native_episodes':0,'optimizer_steps':0}
'''
needle="for name in ['progress.json',";assert needle in s;s=s.replace(needle,extra+'\n'+needle,1)
s=s.replace('print(x.stdout)', '''d=json.loads(x.stdout)
from ptcg_lab.io import atomic_json,utcnow,sha256
folder=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/science-d0-001-live-20261109'
target=folder/'TRAJECTORY_ALIAS_METADATA_CENSUS_001.json';assert not target.exists()
atomic_json(target,{'at':utcnow(),'run_id':d['run_id'],'service':d['service'],'census':d['trajectory_alias_census']})
c=d['trajectory_alias_census']
print(json.dumps({'run_id':d['run_id'],'complete_BO3_summaries':c['complete_BO3_summaries_observed'],'sampled_decisions':c['sampled_learner_decisions_observed'],'candidate_pairs':len(c['candidate_pairs']),'candidate_sampled_decisions':sum(row['complete_learner_decisions'] for row in c['candidate_pairs']),'potential_freed_GiB':c['potential_allocated_bytes_recoverable']/2**30,'free_GiB':c['physical_free_bytes']/2**30,'skipped':c['skipped_series'],'source_files_mutated':0,'receipt_sha256':sha256(target)}))
''')
sys.argv=[str(p),'20261109T112313Z_nt1-d0-science-001_7aea65']
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
