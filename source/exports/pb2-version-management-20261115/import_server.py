import pathlib,hashlib,json,subprocess,tarfile,os
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3')
repo=root/'code'
archive=repo/'pb2-source-import-20261115.tar.gz'
work=root/'code-worktrees/pb2-archive-20261115'
receipt=root/'code-worktrees/PB2_SOURCE_VERSION_RECEIPT.json'
def git(*args,cwd=repo):return subprocess.check_output(['git','-C',str(cwd),*args],text=True).strip()
assert not receipt.exists() and not work.exists(),'Do not overwrite existing archival work'
before=git('rev-parse','HEAD')
assert before.startswith('035d05c'),('historical server HEAD changed',before)
assert git('diff','--name-only')=='' and git('diff','--cached','--name-only')==''
assert len(git('status','--porcelain').splitlines())==1 and 'pb2-source-import-20261115.tar.gz' in git('status','--porcelain')
work.parent.mkdir(exist_ok=True)
saved=work.parent/archive.name
assert not saved.exists()
archive.rename(saved)
git('worktree','add','-b','archive/pb2-20261115',str(work),'HEAD')
with tarfile.open(saved) as t:
    for m in t.getmembers():
        target=(work/m.name).resolve()
        assert target.is_relative_to(work.resolve()) and m.isfile() and not m.issym(),m.name
        assert m.name.startswith(('research/pb2/','evidence/PB2/','docs/')) or m.name in ['PB2_ARCHIVE_README.md','.gitattributes'],m.name
    t.extractall(work,filter='data')
index=json.loads((work/'research/pb2/EXPERIMENT_INDEX.json').read_text())
counts={}
for arm,info in index['arms'].items():
    manifest=json.loads((work/info['runtime_manifest']).read_text())
    for rel,h in manifest.items():assert hashlib.sha256((work/info['runtime_directory']/rel).read_bytes()).hexdigest()==h,(arm,rel)
    model=root/info['server_model']
    assert hashlib.sha256(model.read_bytes()).hexdigest()==info['model_sha256']
    counts[arm]=len(manifest)
git('add','research/pb2','evidence/PB2','docs/PB2_FINAL_REPORT.md','PB2_ARCHIVE_README.md','.gitattributes',cwd=work)
git('commit','-m','Archive verified PB2 C/D runtime, controller sources and corrected evaluation provenance',cwd=work)
commit=git('rev-parse','HEAD',cwd=work)
git('tag','-a','pb2-source-20261115','-m','Retrospective exact PB2 C/D source archive; no production activation',commit)
git('branch','experiment/pb2-c',commit);git('branch','experiment/pb2-d',commit)
assert git('rev-parse','HEAD')==before and git('status','--porcelain')==''
out={'complete':True,'historical_main_unchanged':before,'source_commit':commit,'branch':'archive/pb2-20261115','tag':'pb2-source-20261115','arm_branches':['experiment/pb2-c','experiment/pb2-d'],'worktree':str(work),'runtime_files_verified':counts,'source_archive_sha256':hashlib.sha256(saved.read_bytes()).hexdigest(),'model_hashes_verified':True,'production_jobs_modified':False,'training_started':False}
receipt.write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out))
