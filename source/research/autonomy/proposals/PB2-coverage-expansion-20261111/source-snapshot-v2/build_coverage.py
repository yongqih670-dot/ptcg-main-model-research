"""Build reviewable coverage evidence from existing and supplemental sources."""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib,json,sys,time
sys.stdout.reconfigure(encoding='utf-8')
ROOT=Path(__file__).resolve().parents[5];TASK=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).parent))
from direct_replay_supplement import read,save,digest,now,OLD

def main():
    started=time.monotonic()
    evidence_path=ROOT/'runs/20261109T192746Z_pb1-audit_04970a/deck-descriptive-evidence.json'
    old=read(evidence_path);baseline={x['deck_sha256']:x for x in old['decks']}
    cards={x['cardId']:x for x in read(ROOT/'ptcg_lab/public_cg/metadata.json')['cards']}
    current_opponents=read(OLD/'C-multi-deck-engineering-20261110/FROZEN_PPO_OPPONENTS.json')['opponents']
    configured={x['exact_deck_sha256']:x for x in current_opponents}
    aggregate={}
    for key,row in baseline.items():
        aggregate[key]={'deck_sha256':key,'archetype':row['archetype'],'ids':row['ids'],'pokemon':row['pokemon'],
            'old_sample_appearances':row['appearances'],'recent_supplement_appearances':0,
            'recent_nonforced_decisions':0,'recent_teacher_display_names':set(),'recent_dates':Counter(),
            'existing_teacher_display_names':row['teacher_name_proxies'],
            'encoder_card_gaps':row['current_parent_UNK_card_ids'],'encoder_attack_gaps':row['current_parent_zero_attack_ids'],
            'configured_opponent_id':configured.get(key,{}).get('id')}
    supp=read(TASK/'SUPPLEMENT_AUDIT.json') if (TASK/'SUPPLEMENT_AUDIT.json').exists() else None
    for row in (supp or {}).get('rows',[]):
        if not row['normal_complete_BO3'] or row.get('duplicate_of_episode_id'):continue
        for d in row['decks']:
            key=d['deck_sha256']
            if key not in aggregate:
                aggregate[key]={'deck_sha256':key,'archetype':d['archetype'],'ids':d['ids'],'pokemon':d['pokemon'],
                    'old_sample_appearances':0,'recent_supplement_appearances':0,'recent_nonforced_decisions':0,
                    'recent_teacher_display_names':set(),'recent_dates':Counter(),'existing_teacher_display_names':[],
                    'encoder_card_gaps':d['inherited_encoder_card_ids_beyond1267'],
                    'encoder_attack_gaps':d['inherited_encoder_attack_ids_beyond1556'],
                    'configured_opponent_id':configured.get(key,{}).get('id')}
            a=aggregate[key];a['recent_supplement_appearances']+=1;a['recent_nonforced_decisions']+=d['nonforced_decisions']
            a['recent_teacher_display_names'].add(d['teacher_display_name']);a['recent_dates'][row['source']['date']]+=1
    rows=[]
    for key,a in aggregate.items():
        a['recent_teacher_display_names']=sorted(a['recent_teacher_display_names']);a['recent_dates']=dict(a['recent_dates'])
        a['is_new_exact_list']=key not in baseline
        a['priority_common_or_recent']=a['old_sample_appearances']>=50 or a['recent_supplement_appearances']>=10
        a['coarse_label_requires_manual_review']=a['archetype'].startswith('Other:')
        a['opponent_status']='existing_exact_deck_policy' if a['configured_opponent_id'] else 'data_only_no_callable_opponent_yet'
        a['card_support_status']='extension_required' if a['encoder_card_gaps'] or a['encoder_attack_gaps'] else 'no_old_static_gap_detected_dynamic_semantics_still_required'
        a['card_rows']=[{'card_id':int(cid),'count':n,'name':cards.get(int(cid),{}).get('name','UNKNOWN')} for cid,n in sorted(a['ids'].items(),key=lambda kv:int(kv[0]))]
        rows.append(a)
    rows.sort(key=lambda a:(not a['priority_common_or_recent'],-a['recent_supplement_appearances'],-a['old_sample_appearances'],a['deck_sha256']))
    arch=defaultdict(lambda:{'exact_lists':0,'old_appearances':0,'recent_appearances':0,'priority_lists':0,'encoder_gap_lists':0})
    for x in rows:
        a=arch[x['archetype']];a['exact_lists']+=1;a['old_appearances']+=x['old_sample_appearances'];a['recent_appearances']+=x['recent_supplement_appearances']
        a['priority_lists']+=int(x['priority_common_or_recent']);a['encoder_gap_lists']+=int(bool(x['encoder_card_gaps'] or x['encoder_attack_gaps']))
    priority=[x for x in rows if x['priority_common_or_recent']]
    gaps=sorted({c for x in priority for c in x['encoder_card_gaps']})
    output={'at':now(),'complete_existing_inventory':True,'supplement_audited':supp is not None,
        'old_evidence':{'path':evidence_path.relative_to(ROOT).as_posix(),'sha256':digest(evidence_path)},
        'old_source_BO3':3999,'old_exact_lists':len(baseline),'old_coarse_labels':len(old['archetypes']),
        'new_unique_exact_lists':sum(x['is_new_exact_list'] for x in rows),'total_exact_lists':len(rows),
        'priority_exact_lists':len(priority),'priority_old_sample_appearance_coverage':sum(x['old_sample_appearances'] for x in priority)/7998,
        'priority_existing_exact_opponents':sum(bool(x['configured_opponent_id']) for x in priority),
        'priority_static_encoder_gap_lists':sum(bool(x['encoder_card_gaps'] or x['encoder_attack_gaps']) for x in priority),
        'old_and_recent_counts_kept_separate_not_a_full_ladder_frequency_claim':True,
        'priority_rule':'old sample>=50seat appearances OR recent supplement>=10seat appearances; descriptive screening, not a strength or BC sufficiency threshold',
        'archetypes':dict(arch),'decks':rows,'priority_card_support_gaps':[{'card_id':c,'name':cards.get(c,{}).get('name','UNKNOWN')} for c in gaps]}
    filename='COVERAGE_WITH_SUPPLEMENT.json' if supp else 'BASELINE_COVERAGE.json';save(TASK/filename,output)
    lines=['# 牌组与配置覆盖清单','',f'已有 {len(baseline)} 套牌表；补充数据识别新增 {output["new_unique_exact_lists"]} 套；当前目录共 {len(rows)} 套。',
        f'优先候选 {len(priority)} 套；覆盖旧样本 {output["priority_old_sample_appearance_coverage"]:.1%} 的席位出场记录。',
        '日期样本、席位出场与真实天梯热度有区别；同一 BO3 的两席不作为独立比赛计算置信区间。',
        '原型名称是旧规则的粗分类；Other 类必须结合完整核心牌表复核。所有精确牌表和卡名保存在同名 JSON。','',
        '| 原型 | 精确牌表数 | 旧样本出场 | 新样本出场 | 优先牌表数 | 存在旧编码缺口的牌表数 |','|---|---:|---:|---:|---:|---:|']
    for name,a in sorted(arch.items(),key=lambda kv:-(kv[1]['old_appearances']+kv[1]['recent_appearances'])):
        lines.append(f'| {name} | {a["exact_lists"]} | {a["old_appearances"]} | {a["recent_appearances"]} | {a["priority_lists"]} | {a["encoder_gap_lists"]} |')
    lines+=['','## 优先具体牌表','',
        '| 牌表 SHA256 前缀 | 原型 | 旧出场 | 新出场 | 当前实际对手 | 卡牌表示 |','|---|---|---:|---:|---|---|']
    for x in priority:
        lines.append(f'| `{x["deck_sha256"][:12]}` | {x["archetype"]} | {x["old_sample_appearances"]} | {x["recent_supplement_appearances"]} | {x["configured_opponent_id"] or "仅有数据，尚无可交互策略"} | {"需补齐" if x["encoder_card_gaps"] or x["encoder_attack_gaps"] else "旧静态检查未发现缺口"} |')
    lines+=['','完整 JSON 中保留全部低频牌表；低频不等于弱，只表示当前公开样本不足。',
        '本目录不激活任何新训练，不改当前牌表、对手权重或模型。']
    (TASK/'COVERAGE.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    save(TASK/('coverage-final-CPU.json' if supp else 'coverage-baseline-CPU.json'),{'at':now(),'CPU_seconds':time.monotonic()-started,'GPU_seconds':0,'accounting_status':'pending_main_controller_reconciliation'})
    print({k:output[k] for k in ['old_exact_lists','new_unique_exact_lists','total_exact_lists','priority_exact_lists','priority_old_sample_appearance_coverage','priority_static_encoder_gap_lists']})

if __name__=='__main__':main()
