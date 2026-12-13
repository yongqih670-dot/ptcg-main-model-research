from pathlib import Path
import subprocess,json,hashlib,datetime
base=Path(__file__).resolve().parent
repo=base/'repository'
def git(*args):
    return subprocess.check_output(['git','-c','safe.directory='+repo.as_posix(),'-c','user.name=PTCG Research Archive','-c','user.email=ptcg-research@localhost','-C',str(repo),*args],text=True).strip()
assert git('rev-parse','HEAD')=='483bb4687bcc9ea6f94fd460b847b0c6aa8e0d92'
git('switch','-c','experiment/pb2-completed')
plan=json.loads((base/'UPLOAD_PLAN.json').read_text())
git('add','--',*plan['paths'])
changed=git('diff','--cached','--name-only').splitlines()
assert set(changed)==set(plan['paths']),('unexpected staging',set(changed)^set(plan['paths']))
git('commit','-m','Archive PB2 C/D runtime provenance and corrected 6800-BO3 results')
commit=git('rev-parse','HEAD')
git('tag','-a','pb2-completed-20261115','-m','PB2 completed training and fair evaluation; publication prepared locally',commit)
assert git('status','--porcelain')==''
server=json.loads((base/'SERVER_SOURCE_VERSION_RECEIPT.json').read_text())
out={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'LOCAL_AND_SERVER_VERSIONED_GITHUB_UPLOAD_BLOCKED',
     'repository':'https://github.com/yongqih670-dot/ptcg-main-model-research','repository_visibility':'public',
     'prepared_public_commit':commit,'prepared_public_tree':git('rev-parse','HEAD^{tree}'),
     'prepared_public_branch':'experiment/pb2-completed','prepared_public_tag':'pb2-completed-20261115',
     'prepared_files':len(changed),'prepared_bytes':plan['total_bytes'],
     'server_source_commit':server['source_commit'],'server_source_branch':server['branch'],'server_source_tag':server['tag'],
     'public_main_changed':False,'github_publication_complete':False,
     'approval_block':'Automatic approval review rejected uploading this specific PB2 source and experiment payload to the public repository; explicit confirmation of this public payload required.',
     'excluded':['weights','raw replays','optimizer/RNG','checkpoints','credentials','live policy/state'],
     'checks':{'source_hashes':336,'public_manifest_files':432,'repository_manifest_files':1762,'BO3':6800,'frozen_bootstrap_comparisons':4},
     'no_training_or_evaluation_started':True,'original_run_files_unchanged':True}
(base/'SYNC_RECEIPT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(base/'README.md').write_text('''# PB2 版本管理交接

服务器实际源码已归档，公开副本已在 `repository/` 独立 Git 仓库提交。
`SYNC_RECEIPT.json` 是同步状态入口；`SERVER_SOURCE_VERSION_RECEIPT.json` 记录服务器原始源码提交。

GitHub 公开上传尚未完成：自动审批要求对这批具体源码载荷的公开发布明确确认。
待发布内容见 `repository/research/pb2/README.md`、`UPLOAD_PLAN.json`（434 个文件，约 5.2 MB）。
不含权重、原始回放、checkpoint、optimizer/RNG、凭证或实时控制状态。

原工作区和服务器训练作业未改动。未来继续发布时，先读取当前 GitHub main 并核对其父提交，
再发布已有准备包；不得强推覆盖他人更新。公开发布完成后回读树/文件，更新本收据和服务器交接索引。
服务器完整原字节与 GitHub 脱敏副本的提交不同，必须保留两套哈希的对应关系。
''',encoding='utf-8')
print(json.dumps(out,ensure_ascii=False))
