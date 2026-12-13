"""Build bounded PB2 archival copies; never edit original run/state files."""
from pathlib import Path
import hashlib,json,re,tarfile,subprocess

ROOT=Path(__file__).resolve().parents[2]
BASE=Path(__file__).resolve().parent
PUBLIC=BASE/'repository'
PRIVATE=BASE/'server-package'
PREFIX='research/pb2'
ACT=ROOT/'research/autonomy/activations/PB2-coverage-20261111'
FAIR=ACT/'baseline-fairness-20261114'
RUNS={'C':'20261112T194624Z_pb2-C-PPO-science-001_c45175','D':'20261113T061637Z_pb2-D-PPO-science-002_6e102c'}
records=[]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode()
def put(root,p,b):
    f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
def sanitize(s):
    for old,new in [('192.0.2.1','<PTCG_SERVER_HOST>'),('/srv/storage4/project_user/ptcg-hybrid-v3','/srv/ptcg-project'),('/srv/storage2/project_user/ptcg-hybrid-v3','/srv/ptcg-retained-hdd2'),('/srv/storage1/project_user/ptcg-hybrid-v3','/srv/ptcg-retained-hdd1')]:s=s.replace(old,new)
    for sep in ['\\\\','\\','/']:
        for old,new in [(f'C:{sep}Users{sep}project_user{sep}.ssh{sep}project_key','<PRIVATE_SSH_KEY>'),(f'D:{sep}Pokemon PTCG','<PRIVATE_WORKSPACE>'),(f'C:{sep}Users{sep}project_user','<PRIVATE_HOME>')]:s=s.replace(old,new)
    s=s.replace('project_user','project_user').replace('project_user','project_user')
    s=re.sub(r'GPU-[0-9a-fA-F-]{30,}','<PRIVATE_GPU_UUID>',s)
    s=re.sub(r'\b01a[0-9a-f]{5}-[0-9a-f-]{27,}\b','<PRIVATE_CHAT_ID>',s)
    s=re.sub(r'(?i)DESKTOP-[A-Z0-9]+','<PRIVATE_MACHINE>',s)
    return s
def publish(path,b,source=None,kind='source'):
    out=sanitize(b.decode('utf-8-sig')).encode()
    put(PUBLIC,path,out)
    records.append({'path':path,'source':source,'source_sha256':sha(b),'published_sha256':sha(out),'bytes':len(out),'kind':kind,'sanitized':out!=b})
def source_copy(path,b,source):
    put(PRIVATE,path,b);publish(path,b,source)

training=read(ACT/'PB2_TRAINING_COMPLETED.json')
index={'schema':1,'stage':'PB2','status':'complete','training_started_by_this_publication':False,
       'classification':'inconclusive','source_versioning':'retrospective hash-verified snapshot, not a commit used at dispatch',
       'server_source_branch':'archive/pb2-20261115','server_source_tag':'pb2-source-20261115',
       'public_branch':'experiment/pb2-completed','public_tag':'pb2-completed-20261115','arms':{},
       'corrected_report':'evidence/PB2/PB2_CORRECTED_FINAL_REPORT.json','analysis':'evidence/PB2/FROZEN_NATIVE_COMPARISON_RESULTS.json',
       'next_plan':'evidence/PB2/NEXT_STRENGTH_PLAN.json',
       'large_artifacts':'External local/server originals only; no weights, optimizer, replay or checkpoint payloads in Git.'}
for arm,run in RUNS.items():
    p=ROOT/'runs'/run
    original=read(p/'source-manifest.json')
    hashes=read(BASE/f'{arm}-server-source-hashes.json')
    content={}
    # Full controller source snapshot stays in the private server archive.
    for rel,h in original.items():
        rel=rel.replace('\\','/')
        if rel.split('/')[0] not in ['ptcg_lab','scripts','tests'] or Path(rel).suffix not in ['.py','.json']:continue
        data=(p/'source'/rel).read_bytes()
        assert sha(data)==h,(arm,rel,'original source mismatch')
        content[h]=(rel,data)
        put(PRIVATE,f'{PREFIX}/snapshots/{arm}/controller/{rel}',data)
        if rel.startswith(('scripts/pb2_','tests/test_pb2')):
            publish(f'{PREFIX}/snapshots/{arm}/controller/{rel}',data,f'runs/{run}/source/{rel}')
    for rel,h in hashes.items():
        if h in content:origin,data=content[h];origin=f'runs/{run}/source/{origin}'
        else:data=(BASE/rel).read_bytes();origin=f'server jobs/{run}/control/{rel}'
        assert sha(data)==h,(arm,rel,'actual server runtime mismatch')
        source_copy(f'{PREFIX}/snapshots/{arm}/runtime/{rel}',data,origin)
    put(PRIVATE,f'{PREFIX}/snapshots/{arm}/controller-source-manifest.json',encode(original))
    source_copy(f'{PREFIX}/snapshots/{arm}/server-source-hashes.json',encode(hashes),f'server jobs/{run}/source-hashes.json')
    endpoint=training[arm]
    model=ROOT/endpoint['exported_actor']['model']['path']
    assert sha(model.read_bytes())==endpoint['exported_actor']['model']['sha256']
    index['arms'][arm]={'run_id':run,'training_parent':'Parent' if arm=='C' else 'BC',
        'effective_unique_decisions':endpoint['actual_effective_unique'],'PPO_updates':endpoint['complete_PPO_updates'],
        'model_sha256':endpoint['exported_actor']['model']['sha256'],'local_model':endpoint['exported_actor']['model']['path'],
        'server_model':f'jobs/{run}/model.pt','server_checkpoint':f'jobs/{run}/checkpoint.pt',
        'full_state_semantic_sha256':endpoint['full_state_semantic_sha256'],
        'runtime_directory':f'{PREFIX}/snapshots/{arm}/runtime',
        'runtime_manifest':f'{PREFIX}/snapshots/{arm}/server-source-hashes.json',
        'runtime_files':len(hashes),'state_seal':f'evidence/PB2/{arm}_STATE_SEALED.json'}
    source_copy(f'evidence/PB2/{arm}_STATE_SEALED.json',(p/'SCIENTIFIC_PPO_STATE_SEALED.json').read_bytes(),f'runs/{run}/SCIENTIFIC_PPO_STATE_SEALED.json')

files={
 'PB2_TRAINING_COMPLETED.json':ACT/'PB2_TRAINING_COMPLETED.json',
 'PB2_CORRECTED_FINAL_REPORT.json':FAIR/'PB2_CORRECTED_FINAL_REPORT.json',
 'CORRECTED_PPO_CONCLUSIONS.json':FAIR/'CORRECTED_PPO_CONCLUSIONS.json',
 'FROZEN_NATIVE_COMPARISON_RESULTS.json':FAIR/'analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json',
 'FINAL_CORRECTION_INTEGRITY_VERIFIED.json':FAIR/'FINAL_CORRECTION_INTEGRITY_VERIFIED.json',
 'CORRECTION_PROTOCOL.json':FAIR/'CORRECTION_PROTOCOL.json',
 'NEXT_STRENGTH_PLAN.json':FAIR/'NEXT_STRENGTH_PLAN.json',
 'ORIGINAL_PPO_COVERAGE_AND_UPDATE_DIAGNOSIS.json':FAIR/'ORIGINAL_PPO_COVERAGE_AND_UPDATE_DIAGNOSIS.json',
 'MAIN_SCIENCE_PROTOCOL.json':ACT/'main-scheme-inherited-BC960-20261113/MAIN_SCIENCE_PROTOCOL.json',
 'FROZEN_FINAL_ANALYSIS.json':ACT/'main-scheme-inherited-BC960-20261113/FROZEN_FINAL_ANALYSIS.json',
}
for name,p in files.items():source_copy('evidence/PB2/'+name,p.read_bytes(),p.relative_to(ROOT).as_posix())
off=read(ROOT/'runs/20261114T104346Z_pb2-offline_teacher_99b797/metrics.json')
off={k:v for k,v in off.items() if k!='all500_source_outcomes'}
source_copy('evidence/PB2/OFFLINE_SUMMARY.json',encode(off),'derived from offline metrics; original per-replay identities omitted')
# Evaluation sources are bound to the actual dispatch file manifests.
evalruns=['20261114T130617Z_pb2-baseline_repair_fd8400','20261114T134925Z_pb2-baseline_analysis_ce11f3','20261114T104346Z_pb2-offline_teacher_99b797']
for run in evalruns:
    manifest=read(ROOT/'runs'/run/'SOURCE_INPUTS.json')
    for f in manifest['files']:
        rel=f['path']
        if not rel.startswith('scripts/') or not rel.endswith('.py'):continue
        data=(ROOT/rel).read_bytes()
        assert sha(data)==f['sha256'],('evaluation source changed',rel)
        source_copy(f'{PREFIX}/evaluation/{run}/{rel}',data,f'runs/{run}/SOURCE_INPUTS.json -> {rel}')
    index.setdefault('evaluation_runs',[]).append({'run_id':run,'source_manifest_sha256':sha((ROOT/'runs'/run/'SOURCE_INPUTS.json').read_bytes()),'source_directory':f'{PREFIX}/evaluation/{run}'})

source_copy(f'{PREFIX}/EXPERIMENT_INDEX.json',encode(index),'generated from sealed training endpoints and corrected report')
text='''# PB2 实验归档与文件管理

最新完成阶段：PB2。C 为 Parent→PPO，D 为 BC→PPO。每臂约 32,768 个有效唯一决策、4 次完整更新。Parent 本身有历史 PPO 训练，本结论仅针对本轮新增训练。

公平对照已补齐：四策略各 1,700 个完整 BO3，共 6,800 个。原 240 个错误及费用在私有原件中保留；原 6,560 个有效结果不变。

| 比较（留出面板） | 增益/百分点 | 95% CI/百分点 |
|---|---:|---|
| C − Parent | +1.94 | [-6.67, +10.56] |
| D − BC | -5.00 | [-13.89, +3.89] |
| D − C（主要比较） | -1.67 | [-10.56, +7.22] |

结论：本轮新增 PPO 未获得统计支持的强度提升，整体 inconclusive，未晋级 champion。修正是事后公平性重分析，不是新的盲验证。一个训练种子/臂，不代表跨种子稳定性。

离线 500 条原定回放均处理，其中 151 个符合条件的 BO3、41,313 个非强制决策。Parent/BC/C/D 联合动作准确率分别 66.72%/70.75%/67.06%/70.56%；该指标不是胜率。

## 定位成果

- [实验总索引](EXPERIMENT_INDEX.json)：运行编号、源码位置、模型/完整状态哈希、报告关联。
- [修正最终报告](../../evidence/PB2/PB2_CORRECTED_FINAL_REPORT.json)、[完整结论](../../evidence/PB2/CORRECTED_PPO_CONCLUSIONS.json)。
- [下一步方案](../../evidence/PB2/NEXT_STRENGTH_PLAN.json)：仅提案，未启动。
- `snapshots/C/runtime/`、`snapshots/D/runtime/`：每臂全部 168 个实际服务器运行源码文件。
- `snapshots/*/controller/`：公开精选 PB2 控制器/测试；完整控制器源码保留服务器私有归档。
- `evaluation/`：实际基线修复、分析、离线测试的脚本，已核对派发时哈希。
- [发布来源清单](../../manifests/pb2-publication.json)：原始和公开字节哈希、脱敏标识。

## 版本和保留规则

本次在训练结束后补建版本。不能声称这些 Git 提交在原作业启动时已被绑定。原始运行源码先逐文件匹配冻结哈希，服务器私有版本保存原字节；公开副本移除私人机器地址/用户名等信息，因此部分公开哈希不同。

Git 只保存文本源码、协议、结果摘要、清单和精简统计结局。权重、原始回放、optimizer/RNG、完整 checkpoint 与归档对象保留本地/服务器；公开子集不能单独重放完整训练。

服务器 `jobs/<run_id>/` 原件只读保留；失败作业和恢复引用不可按目录日期随意删除。`engineering/` 存放工程记录，`code/` 保留历史主线，新 PB2 私有版本在独立 worktree。没有修改训练入口或启动任务。

未来实验应在启动前记录代码提交、父模型哈希、协议与输入清单；结束时关联终点、报告和归档确认。更新总索引，不覆盖历史报告；任何清理需先确认完整归档和恢复引用。

运行 `python -B tools/verify_pb2_publication.py` 可验证公开文件哈希、模型索引与完整评测数量，不加载模型或执行训练。
'''
source_copy(f'{PREFIX}/README.md',text.encode(),'generated PB2 report and management guide')
source_copy('docs/PB2_FINAL_REPORT.md',text.replace('(EXPERIMENT_INDEX.json)','(../research/pb2/EXPERIMENT_INDEX.json)').replace('(../../evidence/','(../evidence/').replace('(../../manifests/','(../manifests/').encode(),'generated report')
put(PRIVATE,'PB2_ARCHIVE_README.md',text.encode())
# No modifications to the existing production code tree or live research state.
put(PRIVATE,'.gitattributes',b'* -text\n')
with tarfile.open(BASE/'server-package.tar.gz','w:gz') as tar:
    for p in sorted(PRIVATE.rglob('*')):
        if p.is_file():tar.add(p,arcname=p.relative_to(PRIVATE).as_posix())
put(BASE,'publication-records.json',encode(records))
print(json.dumps({'public_files':len(records),'private_files':sum(p.is_file() for p in PRIVATE.rglob('*')),'archive_bytes':(BASE/'server-package.tar.gz').stat().st_size,'all_runtime_hashes_verified':True}))
