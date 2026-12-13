"""Prepare an additive, byte-preserving public framework delivery."""
import ast,base64,hashlib,json,re,shutil,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
SOURCE=ROOT/'research/framework_optimization/v3_tr13'
TREE=HERE/'tree';PREFIX='research/framework_optimization/v3_tr13'
def read(p):return json.loads(p.read_bytes().decode('utf-8'))
def digest(data):return hashlib.sha256(data).hexdigest()
def gitsha(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def put(name,data):
    p=TREE/name;p.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(data,str):data=data.encode('utf-8')
    p.write_bytes(data)
def jput(name,data):put(name,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
def main():
    if (TREE/PREFIX).exists() or (HERE/'refreshed-rows.json').exists():raise ValueError('Prepared source tree exists; inspect rather than overwrite')
    seed=read(HERE/'remote-before.json');accepted=read(SOURCE/'DELIVERY.json')['files']
    source_rows=[]
    def original(relative):
        p=SOURCE/relative;data=p.read_bytes();key=relative.replace('\\','/')
        if key in accepted and digest(data)!=accepted[key]['sha256']:raise ValueError('Accepted delivery changed: '+key)
        put(PREFIX+'/'+key,data);source_rows.append(dict(path=PREFIX+'/'+key,source_relative_path=key,bytes=len(data),sha256=digest(data)))
    for directory in ['candidate','baseline','benchmarks','tests']:
        for p in sorted((SOURCE/directory).rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts:original(p.relative_to(SOURCE).as_posix())
    for name in ['REPORT.md','PROFILE_RULE.json','server-zero-update.TEMPLATE.json','patches/candidate.diff']:
        original(name)
    for name in ['BASELINE.json','framework-v3-manifest.json','PERFORMANCE_PROTOCOL.json','PERFORMANCE.json','FINAL.json','QUALIFICATION.json','A-real-parent-cold.json','B4-native2-replay-cold.json','SELECTED_PROFILE.json','tests.json','SUPPORT_LEDGER.json','JOB_LEDGER.json']:
        original('reports/'+name)
    protocol=read(SOURCE/'reports/PERFORMANCE_PROTOCOL.json')
    for case in protocol['order']:
        for suffix in ['final.json','replay-cold.json','cadence.json']:original('reports/'+case['label']+'-'+suffix)
    jput(PREFIX+'/SOURCE_PROVENANCE.json',dict(schema=1,kind='Unmodified accepted source and selected numeric evidence',accepted_local_delivery_sha256=digest((SOURCE/'DELIVERY.json').read_bytes()),source_files=source_rows,code_snapshot='Frozen actual TR13 input package, kept separate from repository root production snapshot',raw_training_or_model_payloads_published=False,original_local_files_modified=False))
    jput(PREFIX+'/profile.local-accepted.json',dict(schema=1,scope='Accepted Windows CPU fixed-tape profile only',framework_v3_optimizations=protocol['candidate_switches'],torch_threads=2,CPU_deterministic_algorithms=True,scientific_credit=0,server_activation=False))
    (TREE/PREFIX/'work').mkdir()
    refresh=read(HERE/'remote-refresh.json');remote={x['path']:x for x in seed['tree']['tree'] if x['type']=='blob'}
    refreshed={}
    for name,row in refresh.items():
        data=base64.b64decode(row['content']) if row['encoding']=='base64' else row['content'].encode('utf-8')
        if gitsha(data)!=remote[name]['sha']:raise ValueError('Pinned GitHub file bytes differ: '+name)
        p=HERE/'remote-files'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        refreshed[name]=dict(path=name,bytes=len(data),sha256=digest(data))
    intro=seed['remote_readme']
    if gitsha(intro.encode('utf-8'))!=remote['README.md']['sha']:raise ValueError('Remote README bytes differ')
    section='''## 最新框架 v3（2026-11-01）

[源码、测试与验收说明](research/framework_optimization/v3_tr13/README.md) · [完整工程报告](research/framework_optimization/v3_tr13/REPORT.md)。

相同48完整BO3／8203决策的四例本地CPU固定回放中，包含运行、两点冷恢复和无损归档的中位耗时5350.954 → 3794.181秒，减少29.09%，通过原15%门槛及资源子门槛。首epoch覆盖100%，8个冷恢复点严格匹配；源码和冻结协议哈希随包发布。

本次仅同步独立工程候选与精选证据，默认开关仍关闭；容量事务优化未纳入本地通过配置。未启用服务器v3或科学训练，不将此结果等同GPU训练提速或棋力提升。原始训练数据、权重和完整恢复归档继续保留本地／服务器。

```powershell
python -B tools/verify_framework_v3.py
python -B tools/test_framework_v3_public.py
```

'''
    marker='## 报告与下载'
    if intro.count(marker)!=1:raise ValueError('Remote README anchor changed')
    put('README.md',intro.replace(marker,section+marker))
    put('research/framework_optimization/README.md','> 2026-11-01 更新：最新独立 **[v3源码与CPU验收结果](v3_tr13/README.md)** 已同步，固定回放端到端中位耗时减少29.09%。下文保留2026-10-28候选的原始说明与历史边界。\n\n'+seed['framework_readme'])
    put('tools/verify_curated.py',seed['curated_verifier'])
    (HERE/'refreshed-rows.json').write_text(json.dumps(refreshed,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(prepared_source_files=len(source_rows),source_bytes=sum(x['bytes'] for x in source_rows),pinned_base=seed['base']['sha'],historical_manifest_metadata_refreshed=len(refreshed),existing_scientific_file_contents_changed=False)))
if __name__=='__main__':main()
