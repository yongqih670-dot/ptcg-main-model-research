import pathlib,json,os,time,hashlib,gzip,signal,subprocess,stat,shutil
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');job=root/'jobs'/'20261112T163512Z_pb2-hdd4_release_b34a9d';p=json.loads((job/'ticket.json').read_text());old=pathlib.Path(p['source_root'])
assert root.resolve()==root and old.resolve()==old and not old.is_symlink() and os.getuid()==1005
for folder in [old,root]:assert json.loads((folder/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(folder)}
signal.alarm(max(1,int(p['deadline_unix']-time.time())))
def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as s:
  while b:=s.read(1024*1024):h.update(b)
 return h.hexdigest()
def write(f,d):
 raw=json.dumps(d,sort_keys=True).encode();t=f.with_name(f.name+'.partial')
 with t.open('wb') as s:s.write(raw);s.flush();os.fsync(s.fileno())
 os.replace(t,f)
def props():
 x=subprocess.run(['systemctl','--user','list-units','--type=service','--state=running','--all','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],capture_output=True,text=True,check=True,timeout=10)
 assert all('ptcg-hybrid-hdd4-release-b34a9d.service' in line for line in x.stdout.splitlines()),x.stdout
props()
accept=json.loads((root/'jobs'/p['environment_run_id']/'metrics.json').read_text());assert accept['complete'] and accept['Git_HEAD_and_all_refs_and_clean_worktree_preserved'] and accept['CPU_recovery']['BC_positive_steps']==869 and accept['invalid_actions']==accept['random_fallbacks']==0
f=root/'jobs'/p['copy_run_id']/'full-copy-manifest.json.gz';assert digest(f)==p['copy_manifest_sha256'];manifest=json.loads(gzip.decompress(f.read_bytes()))
rows=[r for r in manifest['files'] if r['type']!='directory' and '/' in r['path'] and not any(r['path'].startswith(prefix) for prefix in p['keep'])]
header={'source_root':p['source_root'],'target_root':p['target_root'],'copy_manifest_sha256':p['copy_manifest_sha256'],'kept_prefixes':p['keep'],'rollback_latest_source':p['latest_source'],'rollback_input_capsule':p['input_capsule'],'planned_paths':len(rows)}
raw=(json.dumps(header,sort_keys=True,separators=(',',':'))+'\n'+''.join(json.dumps(r['path'])+'\n' for r in rows)).encode();plan_sha=hashlib.sha256(raw).hexdigest()
for row in rows:
 src=old/row['path'];dst=root/row['path'];assert src.parent.resolve().is_relative_to(old) and dst.parent.resolve().is_relative_to(root)
 a=src.lstat();assert a.st_uid==1005 and [a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns]==row['identity']
 b=dst.lstat();assert b.st_uid==1005
 if row['type']=='file':assert stat.S_ISREG(a.st_mode) and stat.S_ISREG(b.st_mode) and [b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns]==row['destination_identity'] and len(row['sha256'])==64
 else:assert stat.S_ISLNK(a.st_mode) and stat.S_ISLNK(b.st_mode) and os.readlink(src)==os.readlink(dst)==row['link']
with (job/'RELEASE_PLAN.jsonl.gz').open('xb') as s:s.write(gzip.compress(raw,compresslevel=1,mtime=0));s.flush();os.fsync(s.fileno())
progress={'at_unix':time.time(),'stage':'prepared_waiting_local_ACK','plan_sha256':plan_sha,'copy_manifest_sha256':p['copy_manifest_sha256'],'planned_paths':len(rows),'deleted_paths':0,'source_free_before':shutil.disk_usage(old).free,'all_delete_paths_match_full_hash_copy_manifest':True,'complete':False};write(job/'progress.json',progress)
while not (job/'ACK.json').exists():
 assert time.time()<p['deadline_unix']-120;time.sleep(1)
ack=json.loads((job/'ACK.json').read_text());assert ack['plan_sha256']==plan_sha and ack['copy_manifest_sha256']==p['copy_manifest_sha256'] and ack['new_location_actual_work_complete'] and ack['no_current_recovery_requires_deleted_HDD2_paths']
props();start=time.monotonic()
for index,row in enumerate(rows):
 assert time.time()<p['deadline_unix']-60
 src=old/row['path'];a=src.lstat();assert src.parent.resolve().is_relative_to(old) and [a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns]==row['identity'] and a.st_uid==1005
 src.unlink()
 if (index+1)%250==0:
  progress.update(at_unix=time.time(),stage='releasing_verified_duplicates',deleted_paths=index+1);write(job/'progress.json',progress)
  delay=(index+1)/500-(time.monotonic()-start)
  if delay>0:time.sleep(delay)
for directory in reversed([r for r in manifest['files'] if r['type']=='directory']):
 path=old/directory['path'];relative=directory['path']+'/'
 if any(relative.startswith(prefix) or prefix.startswith(relative) for prefix in p['keep']):continue
 if not path.exists():continue
 a=path.lstat();assert path.resolve().is_relative_to(old) and not path.is_symlink() and (a.st_dev,a.st_ino)==tuple(directory['identity'][:2]) and a.st_uid==1005
 try:path.rmdir()
 except OSError:pass
assert (old/'code/.git').is_dir() and (old/'.venv/bin/python').is_symlink() and (old/'jobs'/p['latest_source']/'recovery-v2.json').is_file()
progress.update(at_unix=time.time(),stage='complete',complete=True,deleted_paths=len(rows),source_free_after=shutil.disk_usage(old).free,new_free_bytes=shutil.disk_usage(root).free,rollback_prefixes_retained=p['keep'],all_original_full_data_retained_on_HDD4=True,old_receipts_not_rewritten=True)
write(job/'progress.json',progress);write(job/'metrics.json',progress)
