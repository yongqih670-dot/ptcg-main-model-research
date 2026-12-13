"""Freeze audited source BO3s and stage the single-component decision."""
import argparse
from collections import Counter,defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,BASE,OWNER,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,dispatch,idle,original_archive

AUDIT=BASE/'retaliation-20261124'
WORKER='scripts/hs4_retaliation_worker.py'
RUNTIME=(WORKER,'scripts/hs4_retaliation_report.py','ptcg_lab/hs4_replay_audit.py','scripts/hs4_pressure_probe.py',
         'ptcg_lab/hs4_response_policy.py','ptcg_lab/hs4_repaired_prior.py','ptcg_lab/hs1_replay_labels.py','ptcg_lab/hs3_hand_reset.py')


def legacy_rows(domain,row):
    for root in row['roots']:
        if domain=='boss':
            fact=root['factual']; y=fact['windows'][1]['net_prizes'][1-row['candidate_seat']]>0
            result=root['banks'].get('current_hand',{}).get('0'); public_sha=fact['public_sha256']
            p=[r['windows'][1].get('opp_net_prizes',0) for r in result] if result else None
        else:
            fact=root; y=root['factual_opponent_prizes']>0; public_sha=root['public_root_sha256']
            p=root.get('calibration',{}).get('current_hand',{}).get('old')
        probability=sum(v>0 for v in p)/len(p) if p and None not in p else None
        if probability is None:
            cls='missing'
        elif probability<=.25:
            cls='miss' if y else 'negative'
        elif probability>=.5:
            cls='hit' if y else 'false_alarm'
        else:
            cls='middle'
        yield {'step':fact['step'],'round':fact['round'],'turn':fact['turn'],'weight':root['weight'],
               'public_sha256':public_sha,'factual':y,'old_root_probability':probability,'class':cls}


def register(created):
    began=time.monotonic()
    with exclusive(LOCK):
        state,policy=(read_json(AUTONOMY/f'{name}.json') for name in ('state','policy')); idle(state); h=state['forward_phases']['HS4']
        if 'retaliation' in h or h['boss']['goal']['status']!='complete' or h['pressure']['goal']['status']!='complete':
            raise ValueError('The immediately prior studies must be sealed')
        pressure=h['pressure']; boss=h['boss']; b=read_json(verify(boss['protocol'])); p=read_json(verify(pressure['forward_contract']))
        for key in ('response_model','source_roster','card_metadata','base_diagnostic_protocol','repair_protocol'):
            if b[key]!=p[key]:
                raise ValueError('Boss and Judge source policy differs for '+key)
        archives=[original_archive(pressure['runs']['source']),original_archive(h['combo']['runs']['source'])]
        metrics={'judge':read_json(verify(pressure['pholdout_metrics'])),'boss':read_json(verify(boss['development_metrics']))}
        population=[]; cell=defaultdict(list)
        for domain,m in metrics.items():
            for row in map(json.loads,verify(m['source_journal']).read_bytes().splitlines()):
                base={key:row[key] for key in ('series_id','source_SHA256','public_trajectory_SHA256','candidate_seat','opponent_id','family','replay')}
                roots=list(legacy_rows(domain,row)); population.append({**base,'domain':domain,'roots':roots})
                for root in roots:
                    cell[(domain,root['class'],base['family'])].append((base,root))
        if Counter(r['domain'] for r in population)!=Counter({'judge':224,'boss':192}) or sum(len(r['roots']) for r in population)!=625:
            raise ValueError('Historical mechanism population differs')
        sampled={}
        for (domain,kind,_),entries in sorted(cell.items()):
            ordered=sorted(entries,key=lambda pair:priority(f'HS4-retaliation:2026112402:{pair[0]["source_SHA256"]}:{pair[1]["step"]}'))
            pick=min(len(ordered),6 if kind in ('miss','hit','negative') else 3)
            for base,root in ordered[:pick]:
                key=(domain,base['source_SHA256'])
                subject=sampled.setdefault(key,{**base,'domain':domain,'roots':[]})
                subject['roots'].append({**root,'audit_inclusion_probability':pick/len(ordered)})
        gathered=[(subject,root) for subject in sampled.values() for root in subject['roots']]
        # Match to factual-positive and factual-negative controls by family, then within-family opponent and turn.
        for subject,root in gathered:
            if root['class']!='miss':
                continue
            controls={}
            for cls in ('hit','negative'):
                eligible=[(other,ctrl) for other,ctrl in gathered if other['domain']==subject['domain'] and other['family']==subject['family']
                          and ctrl['class']==cls and other['source_SHA256']!=subject['source_SHA256']]
                if eligible:
                    match,detail=min(eligible,key=lambda pair:(pair[0]['opponent_id']!=subject['opponent_id'],
                            abs(pair[1]['turn']-root['turn']),priority(pair[0]['source_SHA256']+str(pair[1]['step']))))
                    controls[cls]={'source_SHA256':match['source_SHA256'],'step':detail['step']}
            root['matched_controls']=controls
        if AUDIT.exists():
            raise ValueError('The retaliation activation already exists')
        AUDIT.mkdir(); ledger=AUDIT/'HISTORICAL_POPULATION.json'; sources=AUDIT/'AUDIT_SOURCES.json'; authority=AUDIT/'AUTHORITY.json'
        atomic_json(ledger,{'at':utcnow(),'data':population,'source_journals':{k:v['source_journal'] for k,v in metrics.items()}})
        subjects=[sampled[k] for k in sorted(sampled)]
        atomic_json(sources,{'at':utcnow(),'subjects':subjects,'archives':archives,
            'sampling':'Within domain, historical miss/control class and opponent family. At most 6 per miss/hit/negative, otherwise 3. Match within family by opponent then turn, independent native inputs hashed before opening one more label.'})
        atomic_json(authority,{'at':utcnow(),'thread_id':OWNER,'goal_created':created,
            'request':'Direct user instruction relayed from thread 00000000-0000-0000-0000-a44f3d805218. Find root cause, fix one proven component, validate jointly before any formal BO3, adjust budget by measured need.',
            'dependencies':[pressure['closure'],boss['closure']]})
        out=AUDIT/'PROTOCOL.json'
        atomic_json(out,{**{k:b[k] for k in ('response_model','source_roster','card_metadata','base_diagnostic_protocol','repair_protocol','fresh_schedule','exclusion_index')},
            'at':utcnow(),'authority':ref(authority),'development_sources':ref(sources),'historical_population':ref(ledger),
            'runtime_bindings':[ref(ROOT/x) for x in RUNTIME],
            'audit':{'worlds':4,'value_worlds':2,'resource_worlds':12,'next_turn_action_limit':128,'terminal_actions':1536,'terminal_turns':36},
            'method':'At the factual first opponent decision, pair old response on exact hidden-slot facts, the same factual stock with hidden draw order permuted, and the repaired proposal with defending current hand fixed. Validate recorded actions only when normalized visible state and ordered legal menu agree. Correctly remap native Card serials bijectively. Quantify boundary and lookahead ranking independently, with matched visible/prize proof and terminal suffix RNG separated. All hidden facts stay offline.',
            'inference':'Original population estimates use every archived cohort BO3 and original inverse opportunity weight. An enriched audit uses inverse class-family sampling plus full-source BO3 clustered bootstrap. A missed route can be attributed to ordered opponent actions only if the legal factual route truly ends with a positive net prize and old response on the identical starting resources and seed misses. Report stochastic mismatch/unsupported separately.',
            'decision':{'bootstrap_seed':2026112403,'bootstrap_replicates':12000,'min_witness_BO3':30,'min_family_share':.25,
                        'min_repeatable_teacher_win_rate':.50,'min_exact_coverage':.70,'min_family_rescue_CI_lower':.10,
                        'fresh_validation':{'source_BO3':384,'per_opponent':48,'per_seat_per_opponent':24,
                                            'policy_seed':2026112404,'root_seed':2026112405,'bootstrap_seed':2026112406,
                                            'same_sources_for_each_arm':True,'maximum_sampled_roots_per_source_per_domain':2},
                        'validation':'If a concrete component is identified, freeze an independent source schedule before collection. New model must improve next-turn prize Brier and centered Brier (positive 95% lower), reduce absolute bias >=25%, and demonstrate discrimination within Boss and Judge strata. Selected-A gain >=+2.5 pp and censoring/BO3 95% lower >0, also positive lower vs old selector. Minimum 30 independent changed BO3 and 80% coverage for relevant arms. Only then actual frozen A matchups, 1640 per arm and +5 pp point and 95% lower >0.'},
            'runtime':{'development_seconds':6600,'source_download_seconds':1800,'fixture_seconds':420}})
        used=state['budget_used']; cfg=policy['budget']
        if used['cpu_job_wall_hours']+(6600+420)/3600>cfg['cpu_job_wall_hours_max']-cfg['cpu_job_wall_hours_reserved_final']:
            raise ValueError('The fact route audit would consume the final CPU reserve')
        before=cfg['executed_research_experiments_max']; reserved=policy['stopping']['new_raw_research_runs_reserved_final']
        cfg['executed_research_experiments_max']=max(before,used['executed_research_experiments']+reserved+1)
        budget=AUDIT/'BUDGET_AMENDMENT.json'
        atomic_json(budget,{'at':utcnow(),'protocol':ref(out),'before_raw_cap':before,'after_raw_cap':cfg['executed_research_experiments_max'],
             'added':'One shared CPU audit of existing archives','final_CPU_GPU_raw_reserves_preserved':True})
        atomic_json(AUTONOMY/'policy.json',policy)
        h['retaliation']={'status':'fixture_admitted','authority':ref(authority),'protocol':ref(out),'budget_amendment':ref(budget),
            'runs':{},'baseline_budget_used':dict(used),'goal':{'thread_id':OWNER,'created_unix':created,'status':'active'}}
        used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in AUDIT.iterdir())/2**30
        state.update(current_phase='HS4_RETALIATION_REGISTERED',next_action='Accept exact-resource originals and matched hidden-resource perturbations')
        save(state)
        print(json.dumps({'protocol':ref(out),'full_source_BO3':len(population),'full_root_count':625,
                          'audited_source_BO3':len(subjects),'audited_root_count':len(gathered)}),flush=True)


def fixture():
    import torch
    from scripts.hs4_pressure_probe import load_models
    from scripts.hs4_retaliation_worker import run_source

    torch.set_num_threads(1); began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); phase=state['forward_phases']['HS4']['retaliation']
        if phase['status']!='fixture_admitted':
            raise ValueError('No registered offline fact-witness fixture')
        contract=read_json(verify(phase['protocol'])); roster=read_json(verify(contract['source_roster']))
        for binding in contract['runtime_bindings']:
            verify(binding)
        source=read_json(verify(contract['development_sources'])); context=load_models(contract,roster,roster['windows_native'])
        def check():
            if time.monotonic()-began>contract['runtime']['fixture_seconds']:
                raise TimeoutError('Offline fact witness fixture reached reserve')
        rows=[]
        with ExitStack() as stack:
            archives=[stack.enter_context(ZipFile(ROOT/item['path'])) for item in source['archives']]
            for domain in ('boss','judge'):
                for name in ('miss','hit','negative'):
                    sample=next(row for row in source['subjects'] if row['domain']==domain and any(x['class']==name for x in row['roots']))
                    row={**sample,'roots':[next(x for x in sample['roots'] if x['class']==name)]}
                    rows.append(run_source(archives,row,context,contract['audit'],check))
        samples=[r for row in rows for r in row['roots']]
        matches=sum(entry['teacher']['status']=='matched' for root in samples for entry in root.get('anchored',{}).get('exact',[]))
        if sum(r['anchor_status']=='complete' for r in samples)<4 or matches<4:
            raise ValueError('Fixture lacks exact legal-route verification in both archival domains')
        trace=AUDIT/'FIXTURE_TRACES.json'; proof=AUDIT/'NATIVE_FIXTURE.json'
        atomic_json(trace,rows)
        atomic_json(proof,{'at':utcnow(),'protocol':phase['protocol'],'fixture_roots':len(samples),'exact_legal_route_worlds':matches,
             'bound_traces':ref(trace),'fresh_data_reads':0,'optimizer_steps':0,'CPU_seconds':time.monotonic()-began})
        phase.update(status='development_admitted',fixture=ref(proof),analysis_runtime=ref(ROOT/'scripts/hs4_retaliation_report.py'))
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=(trace.stat().st_size+proof.stat().st_size)/2**30
        state.update(current_phase='HS4_RETALIATION_DEVELOPMENT_ADMITTED',next_action='Run both domains of factual route and value audits')
        save(state)
        print(json.dumps(read_json(proof)),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('mode',choices=('register','fixture','development')); ap.add_argument('--goal-created',type=int)
    args=ap.parse_args()
    if args.mode=='register':
        register(args.goal_created)
    elif args.mode=='fixture':
        fixture()
    else:
        dispatch('development',family='retaliation',directory=AUDIT,worker=WORKER)
