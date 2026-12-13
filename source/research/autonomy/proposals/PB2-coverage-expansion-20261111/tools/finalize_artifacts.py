"""Finalize explicitly requested coverage/data artifacts; never start model work."""
from pathlib import Path
from collections import Counter,defaultdict
import ipaddress,json,os,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[5];TASK=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True;sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0,str(Path(__file__).parent))
from direct_replay_supplement import read,save,digest,now,idle,OLD


def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':digest(p)}
def size():return sum(p.stat().st_size for p in TASK.rglob('*') if p.is_file())


def main():
    started=time.monotonic();idle()
    if (TASK/'COMPLETION_RECEIPT.json').exists():raise ValueError('Final artifacts already sealed')
    lock=ROOT/'research/autonomy/job.lock';tag='PB2-coverage-final-artifacts-20261111'
    with lock.open('x',encoding='utf-8') as f:
        json.dump({'run_id':tag,'pid':os.getpid(),'created':psutil.Process().create_time(),'scope':'short requested artifact/accounting finalization only'},f)
    try:
        before=size();audit=read(TASK/'SUPPLEMENT_AUDIT.json');coverage=read(TASK/'COVERAGE_WITH_SUPPLEMENT.json')
        if not audit['complete'] or audit['source_files']!=400:raise ValueError('Frozen400 source audit incomplete')
        if not coverage['supplement_audited']:raise ValueError('Coverage not refreshed after audit')
        batches=[read(p) for p in sorted(TASK.glob('download-batch-*/DOWNLOAD_ACCOUNTING.json'))]
        sources=[r for b in batches for r in b['complete_files']]
        expected={str(r['episode_id']) for r in read(TASK/'SUPPLEMENT_MANIFEST.json')['episodes']}
        if len(sources)!=400 or {r['episode_id'] for r in sources}!=expected:raise ValueError('Original frozen sources differ')
        if not all(r['lossless_roundtrip_verified'] for r in sources):raise ValueError('Lossless original preservation incomplete')
        old=read(ROOT/'runs/20261109T192746Z_pb1-audit_04970a/audit-series.json')
        reserved={str(r['episode_id']) for r in read(OLD/'OFFLINE_TEST_500_IDS_FROZEN.json')['episodes']}
        original_ids={str(r['episode_id']) for r in read(OLD/'CORPUS_4000_FROZEN_MANIFEST.json')['episodes']}
        if expected&reserved or expected&original_ids:raise ValueError('Old/test overlap')
        rows=[r for r in audit['rows'] if r['normal_complete_BO3'] and not r.get('duplicate_of_episode_id')]
        priority=[d for d in coverage['decks'] if d['priority_common_or_recent']]
        recent_seats=sum(d['recent_supplement_appearances'] for d in coverage['decks'])
        recent_priority=sum(d['recent_supplement_appearances'] for d in priority)
        coverage.update(recent_usable_BO3=len(rows),recent_seat_appearances=recent_seats,
            priority_recent_sample_appearance_coverage=recent_priority/recent_seats if recent_seats else None,
            source_audit=ref(TASK/'SUPPLEMENT_AUDIT.json'))
        save(TASK/'COVERAGE_WITH_SUPPLEMENT.json',coverage)
        with (TASK/'COVERAGE.md').open('a',encoding='utf-8') as f:
            f.write(f'\n新增正常且不重复的完整 BO3：{len(rows)}；优先配置覆盖新增样本 {recent_priority}/{recent_seats} 个席位出场（{recent_priority/recent_seats:.2%}）。\n')
        deck_index=defaultdict(list)
        for r in old['series']:
            for seat,key in r['deck_hashes'].items():
                deck_index[key].append({'episode_id':r['episode_id'],'group_id':r['group_id'],'seat':int(seat),'period':'old',
                    'date':r['date'],'teacher_display_name':r['teacher_name_proxies'][int(seat)],
                    'nonforced_decisions':r['seat_nonforced_decisions'][seat],
                    'actor_audit_path':r['actor_audit_path'],'actor_audit_sha256':r['actor_audit_sha256']})
        recent_index=[]
        for r in rows:
            recent_index.append({'episode_id':r['episode_id'],'group_id':'PB2/'+r['episode_id'],
                'source':r['source'],'visible_BO3_trajectory_sha256':r['visible_BO3_trajectory_sha256'],
                'date':r['source']['date'],'deck_sha256_by_seat':{str(d['seat']):d['deck_sha256'] for d in r['decks']},
                'split_role':'development_supplement_unassigned_to_new_training_or_validation',
                'scientific_training_admitted':False})
            for d in r['decks']:
                deck_index[d['deck_sha256']].append({'episode_id':r['episode_id'],'group_id':'PB2/'+r['episode_id'],
                    'seat':d['seat'],'period':'recent','date':r['source']['date'],
                    'teacher_display_name':d['teacher_display_name'],'nonforced_decisions':d['nonforced_decisions'],
                    'raw_source_path':r['source']['path'],'raw_sha256':r['source']['raw_sha256']})
        save(TASK/'DECK_SOURCE_INDEX.json',{'at':now(),'split_unit':'whole BO3 group_id; never split seats or turns',
            'teacher_names_are_unverified_proxies':True,'new_training_split_not_yet_activated':True,'decks':dict(deck_index)})
        (TASK/'RECENT_DEVELOPMENT_INDEX.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in recent_index),encoding='utf-8')
        folder=TASK/'decklists';folder.mkdir(exist_ok=True)
        for d in coverage['decks']:
            if sum(x['count'] for x in d['card_rows'])!=60:raise ValueError('Invalid exact60-card list')
            save(folder/(d['deck_sha256']+'.json'),{'deck_sha256':d['deck_sha256'],'cards':d['card_rows'],
                'archetype_provisional':d['archetype'],'priority':d['priority_common_or_recent'],
                'status':'data inventory only; not native policy acceptance','existing_exact_opponent_id':d['configured_opponent_id']})
        backlog=read(TASK/'OPPONENT_IMPLEMENTATION_BACKLOG.json')
        save(TASK/'OPPONENT_IMPLEMENTATION_BACKLOG_BASELINE.json',backlog)
        previous={r['deck_sha256']:r for r in backlog['targets']};targets=[]
        for d in priority:
            first=('resolve shared card/attack encoding gaps before policy admission' if d['encoder_card_gaps'] or d['encoder_attack_gaps'] else
                'reuse exact policy and prior unchanged evidence; assess actual strength' if d['configured_opponent_id'] else
                'obtain callable policy or adapt shared deck-conditioned policy; assess this exact list')
            targets.append({**previous.get(d['deck_sha256'],{}),'deck_sha256':d['deck_sha256'],'archetype':d['archetype'],
                'existing_exact_policy':d['configured_opponent_id'],'card_support_status':d['card_support_status'],'first_action':first,
                'old_appearances':d['old_sample_appearances'],'recent_appearances':d['recent_supplement_appearances'],
                'new_exact_list':d['is_new_exact_list'],'decklist_path':(folder/(d['deck_sha256']+'.json')).relative_to(ROOT).as_posix(),
                'recent_nonforced_decisions':d['recent_nonforced_decisions'],
                'recent_teacher_display_names':d['recent_teacher_display_names'],
                'data_source':'audited old+recent official public development sources; outcome-independent source selection'})
        backlog.update(at=now(),targets=targets,coverage=ref(TASK/'COVERAGE_WITH_SUPPLEMENT.json'),source_index=ref(TASK/'DECK_SOURCE_INDEX.json'))
        save(TASK/'OPPONENT_IMPLEMENTATION_BACKLOG.json',backlog)
        http=[]
        for p in TASK.glob('**/direct-http.jsonl'):
            http.extend(json.loads(line) for line in p.read_text(encoding='utf-8').splitlines() if line.strip())
        if not http or any(r['explicit_proxy_used'] or r['trust_env'] for r in http):raise ValueError('Direct-only evidence differs')
        peers={r['peer'][0] for r in http if r.get('peer')}
        if not peers or any(not ipaddress.ip_address(x).is_global for x in peers):raise ValueError('Unexpected recorded connection peer')
        raw=sum(r['raw_bytes'] for r in sources);stored=sum(r['stored_bytes'] for r in sources)
        charged=sum(b['raw_bytes_charged'] for b in batches)
        state=read(ROOT/'research/autonomy/state.json');ph=state['forward_phases']['PB1']
        if state.get('active_run_id') or state.get('active_job'):raise ValueError('Another project task appeared')
        if state['controller_thread_id']!='00000000-0000-0000-0000-30dcab3ff823':raise ValueError('Original owner changed')
        data_runs=ph['coverage_supplement_data_runs']
        data_seconds=sum(a['counted_execution_seconds'] for rid in data_runs for a in read(ROOT/'runs'/rid/'attempts.json'))
        prep=read(TASK/'LOCAL_PREPARATION_CPU_ACCOUNTING.json')['CPU_seconds']
        final_fee=max(30.,time.monotonic()-started)+read(TASK/'coverage-final-CPU.json')['CPU_seconds']
        save(TASK/'FINAL_PREPARATION_CPU_ACCOUNTING.json',{'at':now(),'CPU_seconds':final_fee,'GPU_seconds':0,
            'scope':'final inventory/index/report processing plus conservatively counted local document preparation',
            'conservative_minimum_document_and_processing_seconds':30,'coverage_final_actual_included':True,'charged_once':True})
        total_cost=data_seconds+prep+final_fee
        stats={'at':now(),'fixed_sources':400,'downloaded_originals':len(sources),'normal_BO3':audit['normal_complete_BO3'],
            'usable_unique_BO3':len(rows),'invalid_sources_preserved':audit['invalid_sources_retained'],
            'duplicate_sources_preserved':audit['duplicate_visible_trajectories'],
            'old_exact_lists':coverage['old_exact_lists'],'new_exact_lists':coverage['new_unique_exact_lists'],
            'total_exact_lists':coverage['total_exact_lists'],'priority_exact_lists':len(priority),
            'priority_old_appearance_coverage':coverage['priority_old_sample_appearance_coverage'],
            'priority_recent_appearance_coverage':recent_priority/recent_seats,
            'priority_existing_exact_callable_opponents':coverage['priority_existing_exact_opponents'],
            'priority_inherited_static_encoder_gap_lists':coverage['priority_static_encoder_gap_lists'],
            'raw_original_bytes':raw,'compressed_original_bytes':stored,'raw_attempt_bytes_charged':charged,
            'CPU_seconds_charged_including_all_preparation':total_cost,'GPU_seconds':0,
            'registered_data_runs':data_runs,'observed_source_versions':dict(Counter(r['module_version'] for r in rows)),
            'unknown_public_metadata_card_ids':sorted({c for r in rows for d in r['decks'] for c in d['unknown_public_metadata_card_ids']}),
            'new_nonforced_decisions':sum(d['nonforced_decisions'] for r in rows for d in r['decks']),
            'http_records':len(http),'recorded_peer_IPs':sorted(peers),'application_proxy_disabled':True,'proxy_fallback_used':False,
            'system_proxy_settings_unchanged':True,'old_source_ID_overlap':0,'reserved_test_ID_overlap':0,'test_payloads_unopened':True,
            'new_scientific_training_started':False,'new_callable_opponents_created':0,'old_scientific_state_preserved':True}
        save(TASK/'SUPPLEMENT_SUMMARY.json',stats)
        s=stats
        report=f'''# 下一阶段方案和补充数据交付

已完成用户要求的方案修订与补充开发回放；尚未启动新模型训练或构建新的可交互对手。

## 实际数据

- 官方 Kaggle 2026-11-09、2026-11-10 日公开数据集版本 1，各 200 场，共下载 **{s['downloaded_originals']} 个原始回放**。
- 正常完整 BO3 {s['normal_BO3']}；去重后可用 {s['usable_unique_BO3']}；异常 {s['invalid_sources_preserved']}；重复 {s['duplicate_sources_preserved']}。异常和重复原件均保留。
- 新识别 **{s['new_exact_lists']} 套精确牌表**，原 {s['old_exact_lists']} 套增至 **{s['total_exact_lists']} 套**；优先建设 **{s['priority_exact_lists']} 套**，覆盖旧样本 {s['priority_old_appearance_coverage']:.2%}、新样本 {s['priority_recent_appearance_coverage']:.2%} 的席位出场记录。
- 新增非强制决策 {s['new_nonforced_decisions']:,}。逐 BO3 与牌表的来源索引已生成，尚未替代新模型的特征转换、数据划分和实际对战。
- 上述优先配置中，仅 {s['priority_existing_exact_callable_opponents']} 套已有对应的精确牌表可交互对手，{s['priority_inherited_static_encoder_gap_lists']} 套有继承编码静态缺口。**回放数据覆盖不等于已经拥有相同数量的训练对手。**
- 与原开发源及封存 500 测试 ID 的交集均为 0；未打开测试回放。

## 下载与费用

- 原始数据 {raw/2**30:.3f} GiB，无损 gzip 实存 {stored/2**30:.3f} GiB；按每次尝试计入原始下载额度 {charged/2**30:.3f} GiB。
- 每文件保留原始长度、原始/压缩 SHA256、压缩恢复一致性证据和官方来源/版本。
- 应用层强制禁用代理，连接日志记录官方服务公网地址，无代理回退；未修改系统代理或其他进程配置。此证据不检查系统透明网络隧道。
- 本任务数据作业及目录、方案、汇总处理合计计费 {total_cost/3600:.4f} CPU 作业小时，GPU 0；收据已同步原有预算，未提高任何限额。

## 修订后的推进顺序

1. 按 `OPPONENT_IMPLEMENTATION_BACKLOG.json` 建设热门原型的具体配置，复用已有策略和共同运行时检查；新增卡牌表示只做必要差异验证。
2. 旧期/近期分别检查可交互配置覆盖；用统一开发面板比较最多三个己方候选，固定精确牌表和对手抽样分布。
3. 当前主 BC960 已完成，旧终点评测 149/200 胜（74.5%），父模型为 78%；不能将它直接当成已证明更强的起点。匹配己方牌表、教师来源和编码后，再决定复用还是单独登记新的 BC。
4. 主控制器一次性核算剩余算力、所需 raw 和评测量，再冻结并执行新的 C/D 对照；本目录提出每臂 32768 有效决策及配置分层评测供其采用，未静默改变旧协议。

## 交付文件

- `NEXT_STAGE_PLAN.md`：修订方案和实际边界。
- `COVERAGE.md`、`COVERAGE_WITH_SUPPLEMENT.json`：全部牌表与优先配置，旧/近期分列。
- `decklists/`：每套精确 60 张配置的卡 ID、卡名和数量。
- `DECK_SOURCE_INDEX.json`：按牌表查找旧/新 BO3 与席位的索引；划分必须以完整 BO3 为单位。
- `RECENT_DEVELOPMENT_INDEX.jsonl`：新开发数据索引，未激活科学训练。
- `SUPPLEMENT_MANIFEST.json`、`SUPPLEMENT_AUDIT.json`、`SUPPLEMENT_SUMMARY.json`：固定源、真实检查与统计。
- `replays/`、`download-batch-*/`、`catalog/`：完整压缩原件和来源/直连/费用记录。

公开每日回放样本不代表完整天梯人口；教师展示名不等于已核实作者或提交身份。具体卡组战术类别仍需结合完整牌表复核。原模型、旧实验、主控制器归属及最终预留保持不变。
'''
        (TASK/'COMPLETION_REPORT.md').write_text(report,encoding='utf-8')
        with (TASK/'NEXT_STAGE_PLAN.md').open('a',encoding='utf-8') as f:
            f.write(f'\n### 已完成的数据增量\n\n实际下载 400 个新源，去重正常完整 BO3 {len(rows)}；新增精确牌表 {coverage["new_unique_exact_lists"]} 套，合计 {coverage["total_exact_lists"]} 套，优先 {len(priority)} 套。优先牌表覆盖旧样本 {coverage["priority_old_sample_appearance_coverage"]:.2%}、近期样本 {recent_priority/recent_seats:.2%}。具体数据路径、策略缺口、费用和限制见 `COMPLETION_REPORT.md`。\n')
        files=['NEXT_STAGE_PLAN.md','COMPLETION_REPORT.md','COVERAGE.md','BASELINE_COVERAGE.json','COVERAGE_WITH_SUPPLEMENT.json',
            'SUPPLEMENT_MANIFEST.json','SUPPLEMENT_AUDIT.json','SUPPLEMENT_SUMMARY.json','DECK_SOURCE_INDEX.json','RECENT_DEVELOPMENT_INDEX.jsonl',
            'OPPONENT_IMPLEMENTATION_BACKLOG.json','DOWNLOAD_SOURCE_V2.json','USER_REQUEST.json','FINAL_PREPARATION_CPU_ACCOUNTING.json',
            'tools/finalize_artifacts.py']
        receipt={'at':now(),'complete':True,'scope':'requested plan revision plus400 public development replay files only',
            'artifacts':[ref(TASK/p) for p in files],'decklist_count':len(coverage['decks']),
            'data_run_receipts':[ref(ROOT/'runs'/rid/'attempts.json') for rid in data_runs],
            'download_receipts':[ref(p) for p in sorted(TASK.glob('download-batch-*/DOWNLOAD_ACCOUNTING.json'))],
            'scientific_training_activated':False,'new_opponent_policy_implementation_activated':False,
            'main_controller_thread_id_preserved':state['controller_thread_id'],'test500_unopened':True}
        save(TASK/'COMPLETION_RECEIPT.json',receipt)
        state['budget_used']['cpu_job_wall_hours']+=final_fee/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(max(0,size()-before)+2**20)/2**30
        ph['support_CPU_receipts'].append(ref(TASK/'FINAL_PREPARATION_CPU_ACCOUNTING.json'))
        ph['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ph['prepared_coverage_revision'].update(status='plan_and400_source_supplement_complete_new_science_not_activated',
            plan=ref(TASK/'NEXT_STAGE_PLAN.md'),completion=ref(TASK/'COMPLETION_RECEIPT.json'),report=ref(TASK/'COMPLETION_REPORT.md'))
        state.update(updated_at=now(),last_completed_action='Requested PB2 coverage revision and400 direct-only supplemental source files completed')
        save(ROOT/'research/autonomy/state.json',state)
        latest=read(ROOT/'research/autonomy/latest-continuation.json')
        latest.update(at=now(),PB1=ph,budget_snapshot=state['budget_used'],prepared_coverage_revision=ph['prepared_coverage_revision'],
            next_action='User-requested next-stage coverage plan and400 direct-only supplemental replay sources are complete. Original main controller reviews NEXT_STAGE_PLAN.md and COMPLETION_REPORT.md before deciding future model/opponent implementation or new C/D science; original scientific inputs and owner preserved.')
        save(ROOT/'research/autonomy/latest-continuation.json',latest)
        print(json.dumps(stats,ensure_ascii=False))
    finally:
        if lock.exists() and read(lock).get('run_id')==tag:lock.unlink()


if __name__=='__main__':main()
