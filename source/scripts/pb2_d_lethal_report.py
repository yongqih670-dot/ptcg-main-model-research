"""Publish whole-BO3 summaries of screened and natively verified bare-D replays."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sys
import time

import numpy as np

from pb2_d_lethal_scan import ROOT, STUDY, checked, reference, read_json, atomic_json, utcnow

FACT = {'D_won_same_turn':'同回合已赢', 'D_won_later':'漏胜，后来赢',
        'D_lost_game':'漏胜，事实输', 'D_drew_game':'漏胜，事实和'}


def rows(ref):
    return [json.loads(line) for line in checked(ref).splitlines()]


def proof_status(window):
    values = [r['status'] for r in window['family_statuses'].values()]
    return ('proved' if 'proved' in values else 'uncovered' if 'uncovered' in values
            else 'no_win_in_scoped_search')


def main_keys(selected):
    return tuple((v['type'],v.get('card_id'),v.get('attack_id')) for v in selected)


def main_sequences(tree, seat):
    if 'all' in tree:
        for child in tree['all']:
            yield from main_sequences(child, seat)
        return
    prefix = main_keys(tree['selected']) if tree['context']==0 and tree['actor']==seat else ()
    if 'next' in tree:
        for suffix in main_sequences(tree['next'], seat):
            yield prefix+suffix
    else:
        yield prefix


def visible_order_change(verified):
    factual = tuple(x for item in verified['factual_same_turn_suffix'] if item['context']==0
                    for x in main_keys(item['selected']))
    return any(seq!=factual and Counter(seq)==Counter(factual)
               for seq in main_sequences(verified['certificate']['tree'],verified['task']['seat']))


def summarize(phase, include_supplement=False, include_boundary=False):
    scan = read_json(STUDY/f'{phase}_PROGRESS.json')
    receipt = read_json(STUDY/f'{phase}_RECEIPT.json')
    proof = read_json(STUDY/f'{phase}_PROOF_V3_RECEIPT.json')
    step = read_json(STUDY/f'{phase}_VERIFIED_CASES_RECEIPT.json')
    saved = rows(proof['proof_journal'])
    screened = {r['series_id']: r for r in rows(receipt['journal'])}
    parity = {(r['series_id'], r['round'], r['turn'], r['family']):r for r in rows(step['verified_cases'])}
    if len({r['series_id'] for r in saved}) != scan['scheduled'] or set(screened) != {r['series_id'] for r in saved}:
        raise ValueError('Proof ledger does not preserve the complete source denominator')
    cells = defaultdict(Counter)
    rounds = defaultdict(Counter)
    totals = Counter()
    roots = Counter()
    certificate_families = defaultdict(Counter)
    final_uncovered = Counter()
    measures = []
    refined = {}
    after_end = set()
    if include_supplement:
        verification = read_json(STUDY/'SUPPLEMENT_VERIFIED_CASES_RECEIPT.json')
        extended = read_json(STUDY/'SUPPLEMENT_PROOF_V3_RECEIPT.json')
        parity.update({(r['series_id'],r['round'],r['turn'],r['family']):r for r in rows(verification['verified_cases'])})
        refined = {(r['series_id'],w['round'],w['turn']):w for r in rows(extended['proof_journal']) for w in r['windows']}
    if include_boundary:
        boundary = read_json(STUDY/'BOUNDARY_PROOF_V3_RECEIPT.json')
        boundary_verify = read_json(STUDY/'BOUNDARY_VERIFIED_CASES_RECEIPT.json')
        after_end = {(r['series_id'],w['round'],w['turn']) for r in rows(boundary['proof_journal']) if r['split']==phase for w in r['windows']}
        parity.update({(r['series_id'],r['round'],r['turn'],r['family']):r for r in rows(boundary_verify['verified_cases'])})
    for row in saved:
        sid = row['series_id']
        src = screened[sid]
        cell_id = row['task']['opponent'], row['task']['seat']
        cell = cells[cell_id]
        if src.get('status'):
            cell[src['status']] += 1
            continue
        cell.update(BO3=1, small_games=len(src['games']), own_turns=src['own_turn_count'],
                    eligible_turns=len(src['windows']))
        for g in src['games']:
            rounds[g['round']]['small_games'] += 1
        stat = Counter()
        series, games = set(), set()
        families_witnessed = {}
        for w in row['windows']:
            rnd = w['round']
            more = refined.get((sid,rnd,w['turn']))
            if more:
                w = {**w,'family_statuses':{**w['family_statuses'],**more['family_statuses']},
                     'unknown':dict(Counter(w['unknown'])+Counter(more['unknown']))}
            st = proof_status(w)
            shifted = (sid,rnd,w['turn']) in after_end
            fact = 'D_won_later' if shifted else w['factual']
            if shifted:
                stat['turn_D_won_after_turn_end'] += 1
            stat.update(candidate_turns=1)
            stat[st] += 1
            rounds[rnd]['candidate_turns'] += 1
            rounds[rnd][st] += 1
            roots.update(w['unknown'])
            if st == 'uncovered':
                for cause in {k.split(':',1)[0] for k in w['unknown']}:
                    final_uncovered[cause] += 1
            for k, family in w['family_statuses'].items():
                certificate_families[k][family['status']] += 1
                if family['status'] == 'proved':
                    families_witnessed.setdefault((rnd,w['turn']),set()).add(k)
            if st == 'uncovered' and fact != 'D_won_same_turn':
                series.add('uncovered_non_same_turn')
                games.add((rnd,'uncovered_non_same_turn'))
                if fact in ('D_lost_game','D_drew_game'):
                    series.add('uncovered_factual_nonwin')
            if st != 'proved':
                continue
            if fact != 'D_won_same_turn':
                reviewed = [parity.get((sid,rnd,w['turn'],f)) for f in families_witnessed[rnd,w['turn']]]
                if not reviewed or any(r is None for r in reviewed):
                    raise ValueError(f'Confirmed missed line lacks official/frozen-D verification: {sid}/{rnd}/{w["turn"]}')
                series.add('any_miss')
                games.add((rnd,'any_miss'))
                if any(r['initial_action_differs'] for r in reviewed):
                    series.add('initial_choice_differs')
                if any(not r['initial_action_differs'] for r in reviewed):
                    series.add('same_initial_choice_different_suffix')
                if any(visible_order_change(r) for r in reviewed):
                    series.add('same_main_choices_reordered')
            stat[f'turn_{fact}'] += 1
            rounds[rnd][f'turn_{fact}'] += 1
            games.add((rnd,fact))
            series.add(fact)
        for rnd, label in games:
            stat[f'game_{label}'] += 1
            rounds[rnd][f'game_{label}'] += 1
        for label in series:
            stat[f'BO3_{label}'] += 1
        if 'D_lost_game' in series and src['bo3']=='loss':
            stat['BO3_factual_series_loss_with_lost_game_miss'] += 1
        if 'any_miss' in series or 'uncovered_non_same_turn' in series:
            stat['BO3_any_certified_miss_or_uncovered_non_same_turn'] += 1
        totals.update(stat)
        cell.update(stat)
        measures.append((cell_id, 'any_miss' in series, 'D_lost_game' in series, 'uncovered_non_same_turn' in series))
    return {'totals':dict(totals), 'cells':[{'opponent':o,'seat':s,**dict(c)} for (o,s),c in sorted(cells.items())],
            'rounds':{i:dict(r) for i,r in sorted(rounds.items())},'unknown_edges':dict(roots),
            'uncovered_turns_by_observed_reason':dict(final_uncovered),
            'family_windows':{f:dict(n) for f,n in certificate_families.items()},
            'verified_BO3':len(measures), 'screen':scan['counts'], 'exact_Miss_case_replays':step['counts']}, measures


def interval(measures, index):
    counts = defaultdict(Counter)
    rng = np.random.default_rng(202612089101+index)
    for r in measures:
        counts[r[0]][r[index]] += 1
    sims, rates = [], []
    for hits in counts.values():
        n = hits.total()
        rate = hits[True]/n
        rates.append(rate)
        sims.append(rng.binomial(n, rate, 20000)/n)
    belt = np.quantile(np.mean(sims, axis=0), [.025, .975]).tolist()
    return {'rate':float(np.mean(rates)), 'CI95':belt, 'bootstraps':20000,
            'unit':'whole BO3 within opponent and physical seat'}


def cost():
    paths = sorted(p for p in STUDY.glob('*.json') if p.name.endswith('_RECEIPT.json')
                   or p.name in {'NATIVE_BUILD.json','NATIVE_BUILD_V2.json','NATIVE_BUILD_V3.json','DEV_NEGATIVE_FIXTURES.json'})
    entries = []
    for p in paths:
        value = read_json(p)
        if 'wall_seconds' in value:
            entries.append({'receipt':reference(p),'local_cpu_job_wall_seconds':value['wall_seconds'],
                            'process_cpu_seconds':value.get('process_cpu_seconds'),
                            'build':p.name.startswith('NATIVE_BUILD')})
    return {'bounded_local_cpu_jobs':entries, 'sum_cpu_job_wall_seconds':sum(r['local_cpu_job_wall_seconds'] for r in entries),
            'sum_reported_python_process_cpu_seconds':sum(r['process_cpu_seconds'] or 0 for r in entries),
            'workspace_artifact_bytes':sum(p.stat().st_size for p in STUDY.rglob('*') if p.is_file()),
            'physical_free_bytes':shutil.disk_usage(ROOT).free,'gpu_job_wall_seconds':0,'new_native_BO3_matches':0,
            'scientific_training_decisions':0,'new_replay_download_bytes':0,
            'clock_scope':'CPU job wall time includes low-priority overlap and actual compiler wall time. Process CPU time excludes compiler CPU. Brief ad hoc read-only commands are outside the per-job receipt sum.'}


def write_markdown(stats, final_path):
    dev, census = stats['development'], stats['census_excluding_development']
    main, development = Counter(census['totals']), Counter(dev['totals'])
    all_counts = main + development
    screened = Counter(dev['screen']) + Counter(census['screen'])
    n = census['verified_BO3']
    sizing = stats['opportunity_intervals']['missed_any']
    ci = '–'.join(f'{100*x:.2f}%' for x in sizing['CI95'])
    cut = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
    confirmed = 'factual_turn_end_audit' in stats
    gain = stats['strength_gates']['slower_candidate_min_gain']
    positions = read_json(STUDY/'ACTUAL_CHOICE_SCREEN_RECEIPT.json')['screens']
    submitted = Counter()
    for screen in positions.values():
        submitted.update(screen['actual_submitted_with_boss_and_attack_offered'])
    title = '# 裸 PB2-D 漏斩杀夜间实验'
    lines = [title,'',f'北京时间 {cut}。'+('回放实验已收尾。' if confirmed else '已完成原生证明与事实输局复查，正在核对官方回合结束标记。'),'',
        f'**冻结裸 D 确实漏过当回合必胜。** 5,600 场均通过来源、实际选招和完整轨迹指纹核验。'
        f'单列 64 场开发后，{n:,} 场中有 {main["BO3_any_miss"]} 场出现已验证漏胜，占'
        f' {100*sizing["rate"]:.2f}%（95% 区间 {ci}）。'
        f'其中 {main["BO3_D_lost_game"]} 场包含一个或多个之后实际输掉的小局。','',
        '## 样本与筛查','',
        f'八个冻结对手 × 两个物理席位，每格 350 场。前 4 场每格用于开发，其余每格 346 场用于全量核查。'
        f'总计 {screened["games"]:,} 个小局、{screened["eligible_turns"]:,} 个裸 D 剩 1–2 奖的己方回合，'
        f'其中 {all_counts["candidate_turns"]:,} 回合至少出现一个直接攻击、赤日或愿增猿入口。','',
        f'赤日与攻击同在一个菜单的筛查线索有 {screened["BO3_boss_attack_same_menu"]:,} 场 BO3、'
        f'{screened["turn_boss_attack_same_menu"]:,} 回合及 {screened["root_boss_attack_same_menu"]:,} 个菜单。'
        f'在这些菜单上，裸 D 实际提交赤日 {submitted["boss"]:,} 次、攻击 {submitted["attack"]:,} 次、'
        f'愿增猿 {submitted["munk"]:,} 次、其他动作 {submitted["other"]:,} 次。','',
        '## 原生证明与事实结果','',
        '| 已证明当回合可赢的结果 | 开发回合 | 全量核查回合 | 全量核查小局 | 全量核查 BO3 |',
        '|---|---:|---:|---:|---:|']
    for key, name in FACT.items():
        lines.append(f'| {name} | {development[f"turn_{key}"]:,} | {main[f"turn_{key}"]:,} | '
                     f'{main[f"game_{key}"]:,} | {main[f"BO3_{key}"]:,} |')
    lines += ['', f'全量核查去重后有 {main["game_any_miss"]} 个小局、{main["BO3_any_miss"]} 场 BO3 发生漏胜。'
              f'带事实小局失利的 {main["BO3_D_lost_game"]} 个来源中，{main["BO3_factual_series_loss_with_lost_game_miss"]} 个原 BO3 也输掉。'
              '这些是原比赛的事实结果，BO3 强度需另用完整对战测量。按结果分组时同一 BO3 可能出现在多行。','',
              f'其中 {main["BO3_initial_choice_differs"]} 场有证书要求改变首个实际提交选项，'
              f'{main["BO3_same_initial_choice_different_suffix"]} 场有证书允许同一首选但要求改变后续选择。'
              f'严格核到同一回合主要行动组成相同、顺序不同的来源有 {main["BO3_same_main_choices_reordered"]} 场。'
              '同一来源可以支持多条路线。','',
              '### 覆盖与未决','',
              '| 路线入口 | 已证明回合 | 搜索范围内无胜回合 | 未覆盖回合 |',
              '|---|---:|---:|---:|']
    for family, name in (('attack','直接攻击'),('boss','赤日后续'),('munk','愿增猿后续')):
        c = Counter(census['family_windows'][family])
        lines.append(f'| {name} | {c["proved"]:,} | {c["no_win_in_scoped_search"]:,} | {c["uncovered"]:,} |')
    unknown = Counter(census['uncovered_turns_by_observed_reason'])
    lines += ['',f'全量核查的 {main["candidate_turns"]:,} 个候选回合中，{main["proved"]:,} 个取得至少一条证书，'
              f'{main["no_win_in_scoped_search"]:,} 个在限定搜索范围内无胜，{main["uncovered"]:,} 个未覆盖。'
              f'未覆盖回合中，节点上限涉及 {unknown["nodes"]:,} 个、隐藏依赖 {unknown["hidden_dependency"]:,} 个、'
              f'未穷举随机性 {unknown["unenumerated_randomness"]:,} 个、超时 {unknown["timeout"]:,} 个、'
              f'超深 {unknown["depth"]:,} 个。原因可重叠。缺回放、原始身份校验失败和缺原生令牌均为 0。','']
    if 'supplement' in stats:
        sup = stats['supplement']
        report = Counter(sup['window_counts'])
        lines += [f'针对有节点截断且事实输局或和局的 {sup["scheduled_windows"]} 个回合（{sup["scheduled_sources"]} 个来源）加深复查。'
                  f'{report["no_win_in_scoped_search"]} 个关闭为限定范围内无胜，{report["uncovered"]} 个保留未覆盖，'
                  f'新增 {report["proved"]} 个证书。开发样本另有 {development["uncovered"]} 个未覆盖回合。','']
    if confirmed:
        boundary = stats['factual_turn_end_audit']
        bc = Counter(boundary['counts'])
        lines += [f'核对了 {boundary["examined_BO3"]:,} 场来源中的 {boundary["original_same_numeric_turn_windows"]:,} 个同回合编号终态。'
                  f'发现 {bc["at_turn_end_or_checkup"]} 个发生在原生回合结束标记之后，按实际顺序归类。'
                  f'因边界查验预算而未读 {bc["unread_budget"]} 个。','']
    lines += ['本次覆盖已进入合法主菜单的三个入口及其后续合法选择。己方需要找到一条合法路线，'
              '对手选择和硬币两面都须封闭全部相关分支。原生引擎处理强制替换、减伤、免疫和击倒结算，'
              '隐藏依赖守卫会标记无法独立于未知区牌面的路线。占位替换仅用于复核引擎一致性。'
              '未封闭的隐藏依赖、随机性和资源上限均会限制结论。'
              '需要改变在先贴能、进化、撤退或其他备战动作才能形成的路线仍在覆盖范围之外。','',
              '### 对手与物理席位','',
              '| 冻结对手 | 席位 | BO3 | 候选回合 | 已证明回合 | 漏胜 BO3 | 含事实输局的 BO3 | 未覆盖回合 |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for row in census['cells']:
        c = Counter(row)
        lines.append(f'| {row["opponent"]} | {row["seat"]} | {c["BO3"]} | {c["candidate_turns"]} | {c["proved"]} | '
                     f'{c["BO3_any_miss"]} | {c["BO3_D_lost_game"]} | {c["uncovered"]} |')
    lines += ['', '| 系列赛局次 | 小局 | 候选回合 | 原 D 同回合赢 | 原 D 后来赢 | 事实输局的漏胜回合 |',
              '|---|---:|---:|---:|---:|---:|']
    for game, row in census['rounds'].items():
        c = Counter(row)
        lines.append(f'| 第 {game} 局 | {c["small_games"]:,} | {c["candidate_turns"]:,} | {c["turn_D_won_same_turn"]:,} | '
                     f'{c["turn_D_won_later"]:,} | {c["turn_D_lost_game"]:,} |')
    lines += ['', '## 可重放案例','',
              '- **事实输局，4811748 第 2 小局第 26 回合。** 裸 D 还差一奖，实际结束回合。愿增猿从己方喵喵 ex 移走三个伤害指示物，击倒剩 30 HP 的备战含羞苞，拿完最后一奖。冻结 D 的 156 次决策前缀逐步吻合。 [原生证据](FIRST_FACTUAL_LOSS_RECEIPT.json)',
              '- **同回合换序，4852628 第 2 小局第 16 回合。** 原序是赤日、愿增猿、愿增猿、喷射头槌，后来输掉小局。将一次愿增猿移到赤日前，可在本回合赢下小局。 [逐案证书](CENSUS_VERIFIED_CASES.jsonl)',
              '- **后来仍赢，4800317 第 2 小局第 9 回合。** 愿增猿先搬伤给利欧路，赤日拉太阳岩，幻影俯冲击倒两只拿完两奖。裸 D 当回合只拿一奖，后来仍赢。 [开发证据](DEV_VERIFIED_CASES.jsonl)',
              '- **反例，4800136 第 1 小局第 13 回合。** 喷射头槌合法，但硬币正反面都无法带来本回合胜利。 [原生反例](DEV_NEGATIVE_FIXTURES.json)',
              '', '~~~powershell', r'.\.venv\Scripts\python.exe scripts/pb2_d_lethal_replay_case.py 4811748 2 26 munk --phase CENSUS', '~~~',
              '',
              '## 独立验证与正式强度','',
              f'已证实的漏胜覆盖率为 {100*sizing["rate"]:.2f}%，95% 区间上端 {100*sizing["CI95"][1]:.2f}%。'
              f'其中经证实且事实输掉小局的来源占 {100*main["BO3_D_lost_game"]/n:.2f}%。'
              f'当前机会覆盖不足以支持较慢候选所需的 {100*gain:.0f} 个百分点增益。'
              '本轮未实施策略改法、未开盲独立改法验证、未启动正式 BO3，强度目标未获验证。'
              '未覆盖回合保留在证据中。','',
              '## 实际消耗','',
              f'本地有回执 CPU 作业累计墙钟 {stats["cost"]["sum_cpu_job_wall_seconds"]/60:.1f} 分钟，'
              f'新增隔离产物 {stats["cost"]["workspace_artifact_bytes"]/2**20:.1f} MiB。'
              'GPU、训练、重赛及回放下载均为零。排队时间在作业记账外。','',
              f'[逐格统计、预算与回执]({final_path.name}) · [冻结协议](PROTOCOL.json) · [官方原生复核汇总](CENSUS_VERIFIED_CASES_RECEIPT.json)','']
    (STUDY/'STAGE_REPORT.md').write_text('\n'.join(lines),encoding='utf-8')


def final():
    t0 = time.monotonic()
    bounded = (STUDY/'BOUNDARY_VERIFIED_CASES_RECEIPT.json').exists()
    dev, _ = summarize('DEV', include_boundary=bounded)
    census, sources = summarize('CENSUS')
    primary = census
    supplemented = (STUDY/'SUPPLEMENT_VERIFIED_CASES_RECEIPT.json').exists()
    if supplemented or bounded:
        census, sources = summarize('CENSUS', include_supplement=supplemented, include_boundary=bounded)
    intervals = {'missed_any':interval(sources,1),'lost_small_game_miss':interval(sources,2),
                 'uncovered_non_same_turn':interval(sources,3)}
    policy = read_json(ROOT/'research/autonomy/policy.json')
    stats = {'at':utcnow(), 'development':dev,'census_excluding_development':census,'opportunity_intervals':intervals,
             'strength_gates':{k:policy['evaluation'][k] for k in ('slower_candidate_min_gain','promotion_delta_ci_lower_must_exceed','final_weighted_gain_vs_anchor_min','final_series_per_policy_max')},
             'cost':cost(),'analysis_wall_seconds':time.monotonic()-t0}
    if supplemented:
        stats['original_census_totals'] = primary['totals']
        stats['supplement'] = read_json(STUDY/'SUPPLEMENT_PROOF_V3_RECEIPT.json')
    if bounded:
        stats['factual_turn_end_audit'] = read_json(STUDY/'BOUNDARY_PROOF_V3_RECEIPT.json')
    dest = 'FINAL_RESULT_VERIFIED.json' if bounded else 'FINAL_RESULT.json' if supplemented else 'CENSUS_RESULT.json'
    atomic_json(STUDY/dest, stats)
    if supplemented:
        write_markdown(stats, STUDY/dest)
    print(json.dumps({'verified_BO3':[dev['verified_BO3'],census['verified_BO3']],
                      'full_scan':dict(Counter(dev['screen'])+Counter(census['screen'])),
                      'development':dev['totals'],'census':census['totals'],'intervals':intervals,
                      'census_unknown':census['unknown_edges'],'cost':stats['cost']['sum_cpu_job_wall_seconds']},indent=2))


if __name__ == '__main__':
    final()
