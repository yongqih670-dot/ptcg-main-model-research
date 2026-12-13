from pathlib import Path
import json,hashlib,re,subprocess,ast
BASE=Path(__file__).resolve().parent;ROOT=BASE.parents[1];REPO=BASE/'repository'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def sha(b):return hashlib.sha256(b).hexdigest()
records=read(BASE/'publication-records.json')
def record(rel,source,kind='generated'):
    b=(REPO/rel).read_bytes()
    r={'path':rel,'source':source,'source_sha256':None,'published_sha256':sha(b),'bytes':len(b),'kind':kind,'sanitized':False}
    for i,old in enumerate(records):
        if old['path']==rel:records[i]=r;break
    else:records.append(r)
server=read(BASE/'SERVER_SOURCE_VERSION_RECEIPT.json')
p=REPO/'research/pb2/EXPERIMENT_INDEX.json';index=read(p)
index['server_source_commit']=server['source_commit']
index['server_source_commit_is_private']=True
index['public_source_provenance']='manifests/pb2-publication.json'
dump(p,index);record('research/pb2/EXPERIMENT_INDEX.json','generated from original seals and verified server commit')
fair=ROOT/'research/autonomy/activations/PB2-coverage-20261111/baseline-fairness-20261114'
scores=read(fair/'CORRECTED_FIXED_SCORES.json')
keys=['series_id','candidate_id','opponent_id','learner_seat','score','result']
compact=[{k:r[k] for k in keys} for r in scores]
p=REPO/'evidence/PB2/compact-scores.json';p.write_text(json.dumps(compact,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')
record('evidence/PB2/compact-scores.json','derived compact outcomes; original corrected-scores SHA256 '+sha((fair/'CORRECTED_FIXED_SCORES.json').read_bytes()),'derived_results')
for rel in ['tools/verify_pb2_publication.py']:record(rel,'generated offline archive verifier')
# Prominent latest science entry; preserve all historical text and framework status.
p=REPO/'README.md';s=p.read_text(encoding='utf-8')
intro='''> **2026-11-15 最新科学归档：PB2 C/D 训练及公平对照已完成。** [PB2 报告与源码导航](research/pb2/README.md) · [统一实验索引](research/pb2/EXPERIMENT_INDEX.json)。四策略共 6,800 个完整 BO3；本轮新增 PPO 没有统计支持的强度提升，结论 inconclusive。C−Parent 留出增益 +1.94pp，D−BC −5.00pp，区间均跨零；未晋级 champion。源码为训练后按运行哈希补建的可追溯归档，当前没有启动新训练。

'''
s=s.replace('最新已公开科学结果为TR16 v107终点评测（2026-11-04）。','以下为历史 TR16 v107 终点评测（2026-11-04）；最新科学结果见上方 PB2。')
s=s.replace('# PTCG 精选研究材料\n\n','# PTCG 精选研究材料\n\n'+intro,1)
s=s.replace('python -B tools/verify_curated.py','python -B tools/verify_pb2_publication.py --bootstrap\npython -B tools/verify_curated.py',1)
p.write_text(s,encoding='utf-8',newline='\n');record('README.md','existing main README plus PB2 current entry')
p=REPO/'manifests/publication-scope.json';scope=read(p)
scope.update(science_snapshot_cutoff_utc='2026-11-14T13:57:51.591809+00:00',latest_result_report='docs/PB2_FINAL_REPORT.md',PB2_source_archive_published=True,PB2_full_corrected_BO3=6800,PB2_classification='inconclusive',PB2_publication_manifest='manifests/pb2-publication.json',PB2_source_versioning_is_retrospective=True)
dump(p,scope);record('manifests/publication-scope.json','updated publication scope')
manifest={'schema':1,'repository':'yongqih670-dot/ptcg-main-model-research','source_commit_private_server':server['source_commit'],'public_sources_sanitized':True,'exact_original_runtime_files_verified':336,'weights_replays_optimizer_checkpoints_uploaded':False,'files':records}
dump(REPO/'manifests/pb2-publication.json',manifest)
# Refresh the repository-wide inventory, preserving all prior records.
p=REPO/'manifests/curated-files.json';rows={r['path']:r for r in read(p)}
for rel in [r['path'] for r in records]+['manifests/pb2-publication.json']:
    b=(REPO/rel).read_bytes();rows[rel]={'path':rel,'bytes':len(b),'sha256':sha(b)}
dump(p,sorted(rows.values(),key=lambda r:r['path']))
paths=[r['path'] for r in records]+['manifests/pb2-publication.json','manifests/curated-files.json']
# Scan exported copies for actual machine identifiers and credential literals, not generic code variable names.
for rel in paths:
    b=(REPO/rel).read_bytes();s=b.decode('utf-8')
    for needle in ['192.0.2.1','project_user','project_user','BEGIN OPENSSH PRIVATE KEY','BEGIN RSA PRIVATE KEY']:
        assert needle not in s,(rel,'private identifier')
    assert not re.search(r'\b(?:ghp_|github_pat_)[A-Za-z0-9_]{25,}',s),(rel,'credential literal')
    assert Path(rel).suffix not in ['.pt','.npz','.zip','.gz','.bin','.key']
    if rel.endswith('.py'):ast.parse(s,filename=rel)
elements=[{'path':rel,'mode':'100644','type':'blob','content':(REPO/rel).read_text(encoding='utf-8')} for rel in paths]
parts=[];part=[];size=0
for e in elements:
    n=len(json.dumps(e,ensure_ascii=False).encode())
    if part and size+n>160000:parts.append(part);part=[];size=0
    part.append(e);size+=n
if part:parts.append(part)
for i,part in enumerate(parts):dump(BASE/f'upload/part-{i:03}.json',part)
dump(BASE/'UPLOAD_PLAN.json',{'files':len(elements),'parts':len(parts),'paths':paths,'total_bytes':sum((REPO/p).stat().st_size for p in paths),'base_commit':'483bb4687bcc9ea6f94fd460b847b0c6aa8e0d92'})
print(json.dumps({'files':len(elements),'upload_parts':len(parts),'bytes':sum((REPO/p).stat().st_size for p in paths),'privacy_and_python_syntax':'PASS'}))
