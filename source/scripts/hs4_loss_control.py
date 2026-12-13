"""Freeze A's replay inventory, native diagnostics, and conditional admission."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,BASE,OWNER,priority,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle,original_archive

LOSS=BASE/'a-losses-20261124'
SOURCE_WORKER='scripts/hs4_loss_worker.py'
RE= re.compile(r'/episode-(\d+)\.json\.gz$')


def references(h,roster):
    linked=[]
    for name,key in (('ac1','diagnostic_metrics'),('pressure','pholdout_metrics'),('value','holdout_metrics'),('combo','holdout_metrics')):
        phase=h if name=='ac1' else h[name]
        metric=read_json(verify(phase[key])); journal=metric.get('source_journal') or phase.get('diagnostic_journal')
        if journal:
            linked.append({'cohort':name,'journal':journal})
    for name in ('response','pressure'):
        k='fit_metrics' if name=='response' else 'pfit_metrics'; m=read_json(verify(h[name][k]))
        linked.append({'cohort':'ac1','fit_corpus':m['corpus'],'stage':name})
    value=read_json(verify(h['value']['fit_metrics']))
    linked.append({'cohort':None,'fit_corpus':value['corpus'],'stage':'value'})
    return linked


def register(created):
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); h=state['forward_phases']['HS4']
        if 'losses' in h or h['retaliation']['goal']['status']!='complete':
            raise ValueError('Expect confirmed closed prior Goal before the frozen-A review')
        previous=read_json(verify(h['retaliation']['final_decision']))
        if previous['read_hand_search_priority']!='lower':
            raise ValueError('Prior authenticated decision did not select the loss audit')
        b=read_json(verify(h['boss']['protocol'])); roster=read_json(verify(b['source_roster'])); a=roster['A']
        deck={'path':a['path']+'/deck.csv','sha256':a['files']['deck.csv']}; model={'path':a['path']+'/model.pt','sha256':a['model_sha256']}
        verify(deck); verify(model)
        training=read_json(ROOT/'configs/pb2-D-PPO-science-002.json')['PB2_opponent_panel']; verify(training)
        league=ref(ROOT/'runs'/a['training_run_id']/'remote-results/league.json')
        archives={'ac1':roster['source_archives']}
        for key in ('pressure','value','combo'):
            archives[key]=[original_archive(h[key]['runs']['source'])]
        LOSS.mkdir(); auth=LOSS/'AUTHORITY.json'; files=LOSS/'ARCHIVE_SCHEDULES.json'; target=LOSS/'PROTOCOL.json'
        same={key:read_json(verify(h[key]['source_metrics']))['schedule'] for key in ('pressure','value','combo')}
        atomic_json(files,{'source_archives':archives,'schedules':{'ac1':roster['schedule'],**same},'canonical_or_fit_journals':references(h,roster),
            'A_frozen_training_opponent_panel':training,'A_observed_training_league':league,'deck':deck,'model':model})
        atomic_json(auth,{'at':utcnow(),'thread_id':OWNER,'goal_created':created,'prior_decision':h['retaliation']['final_decision'],
            'request':'Direct request from thread 00000000-0000-0000-0000-a44f3d805218. Review frozen A common losses, test one legal alternative, and repair only one reproducible mechanism if admitted.'})
        atomic_json(target,{'at':utcnow(),'authority':ref(auth),'inventory_manifest':ref(files),
            **{k:b[k] for k in ('card_metadata','response_model','source_roster','repair_protocol','base_diagnostic_protocol')},
            'fresh_schedule':same['combo'],'exclusion_index':b['exclusion_index'],
            'runtime_bindings':[ref(ROOT/name) for name in ('ptcg_lab/hs4_loss_choices.py','scripts/hs4_loss_screen.py')],
            'development_split':{'combo_per_opponent_seat':24,'value_per_opponent_seat':8,'BO3':512,'selection_seed':2026112410,
                'isolation':'The two archived schedules are development data. Track whole-source compressed and canonical trajectory identities. Neither these sources nor prior A archives can enter newly generated independent validation.'},
            'screen':{'bootstrap_replicates':5000,'bootstrap_seed':2026112411,'minimum_risk_BO3':35,'minimum_opponents':4,
                'minimum_per_seat':8,'paired_max_mechanisms':3,'paired_BO3_per_mechanism':72,
                'association':'Within opponent, seat, coarse own-turn number, pre-action prize relation, number of bench and active energy buckets. Use fixed harmonic coverage of game wins and losses within cells. Outcome labels are used only to diagnose association, never as a proposal input. Separate BO3 recurrence by wins/losses.',
                'order':'Order eligible mechanisms by standardized observed excess risk on game losses times whole-source trigger rate, tie by trigger rate and name. Run up to three as independently sampled legal counterfactuals even if associations are weak.'},
            'native':{'worlds':8,'short_step_limit':128,'terminal_step_limit':1536,'terminal_turn_limit':36,'world_seed':2026112412,
                'primary':'Same actor-visible root and a public-rule world bank. At each root change exactly one legal action, then shared frozen A current-turn continuation and the same old responder/rule suffix in both arms. No hand prediction, no imitation. Public proposal is independent of historical outcomes and counterfactual RNG.',
                'subset':'Hash-select distinct full BO3 for each mechanism balanced over opponent, seat and not by outcome. At most one root per sampled BO3 per mechanism.'},
            'gates':{'min_independent_BO3':30,'min_search_and_paired_terminal_coverage':.8,'minimum_development_gain':.025,'positive_95_lower':True,
                'cross_mechanism_control':'Use 98.33% two-sided clustered CI for each of up to three development mechanisms. Retain all risks and truncation. Require representation on both seats and at least four opponents. Stop if no mechanism passes.',
                'validation_BO3':384,'validation_per_opponent_seat':24,'minimum_validation_gain_vs_A':.025,
                'validation_arms':['A','one-component candidate','simple public rule'], 'formal_BO3_per_arm':1640,'formal_minimum_gain':.05},
            'runtime':{'inventory_seconds':900,'screen_seconds':1500,'development_seconds':6500,'source_download_seconds':1800}})
        used=state['budget_used']; h['losses']={'authority':ref(auth),'protocol':ref(target),'status':'inventory_admitted','runs':{},
            'baseline_budget_used':dict(used),'goal':{'thread_id':OWNER,'created_unix':created,'status':'active'}}
        used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in LOSS.iterdir())/2**30
        state.update(current_phase='HS4_LOSSES_INVENTORY_ADMITTED',next_action='Authenticate full replay identities and freeze whole-BO3 analysis rows')
        save(state); print(ref(target),flush=True)


def inventory():
    began=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json'); idle(state); h=state['forward_phases']['HS4']['losses']
        if h['status']!='inventory_admitted':
            raise ValueError('No frozen archive census slot')
        cfg=read_json(verify(h['protocol'])); manifest=read_json(verify(cfg['inventory_manifest'])); roster=read_json(verify(cfg['source_roster']))
        schedule=read_json(verify(manifest['schedules']['ac1'])); a=roster['A']; policy_sha=a['model_sha256']
        panel=read_json(verify(manifest['A_frozen_training_opponent_panel']))['opponents']; execution=read_json(verify(manifest['A_observed_training_league']))['fixed_training_results']
        decks={x.get('exact_deck_sha256') or x.get('PB2_exact_deck_sha256') for x in panel}; decks.discard(None)
        opponent_meta={}
        for key,v in schedule['opponents'].items():
            p=v['policy']; m=p.get('exact_deck_sha256') or p.get('PB2_exact_deck_sha256') or p.get('PARAMS',{}).get('exact_deck_sha256')
            opponent_meta[key]={'family':v['family'],'same_policy_id_in_training_schedule':any(x['id']==key for x in panel),
             'same_opponent_id_in_last_ppo_ledger':key in execution,'same_deck_in_training_panel':bool(m and m in decks)}
        canon={}; fit=defaultdict(set)
        for item in manifest['canonical_or_fit_journals']:
            if 'journal' in item:
                for row in map(json.loads,verify(item['journal']).read_bytes().splitlines()):
                    if 'public_trajectory_SHA256' in row:
                        canon[row['source_SHA256']]=row['public_trajectory_SHA256']
            else:
                for row in read_json(verify(item['fit_corpus']))['sources']:
                    if row.get('accepted',True):
                        fit[row['source_SHA256']].add(item['stage'])
                    if row.get('public_trajectory_SHA256'):
                        canon.setdefault(row['source_SHA256'],row['public_trajectory_SHA256'])
        sources=[]; cohort_count=defaultdict(Counter); slots=set(); schedule_binding={}
        for cohort,archive_rows in manifest['source_archives'].items():
            spec=read_json(verify(manifest['schedules'][cohort])); schedule_binding[cohort]=spec['policy_seed']
            for bound in archive_rows:
                path=verify({'path':bound['path'],'sha256':bound['sha256']})
                with ZipFile(path) as z:
                    episodes={int(m[1]):name for name in z.namelist() if (m:=RE.search(name))}
                    table=[name for name in z.namelist() if name.endswith('/series.jsonl')]
                    if len(table)!=1:
                        raise ValueError('Original score ledger missing')
                    rows={r['series_id']:r for r in map(json.loads,z.read(table[0]).splitlines())}
                    for sid,name in sorted(episodes.items()):
                        if time.monotonic()-began>=cfg['runtime']['inventory_seconds']:
                            raise TimeoutError('Full archive inventory reached the CPU cap')
                        row=rows[sid]; seat=row['candidate_seat']; opp=row['names'][1-seat]
                        if ((cohort,sid) in slots or row['names'][seat]!=a['id'] or row['identities'][seat]['model_sha256']!=policy_sha
                                or row['statuses']!=['DONE','DONE'] or row['policy_invalid_count'] or row['internal_random_fallback_count']):
                            raise ValueError('Frozen A source identity or reliability failed')
                        slots.add((cohort,sid)); cohort_count[cohort][row['result']]+=1
                        with z.open(name) as stream:
                            digest=hashlib.file_digest(stream,'sha256').hexdigest()
                        sources.append({'cohort':cohort,'series_id':sid,'candidate_seat':seat,'opponent_id':opp,'family':opponent_meta[opp]['family'],
                            'result':row['result'],'games':row['games'],'reported_A_action_count':sum(row['seat_round_calls'][seat].values()),'source_SHA256':digest,
                            'known_trajectory_SHA256':canon.get(digest),'used_by_HS4_component_training':sorted(fit[digest]),
                            'archive':bound['path'],'replay':name,'policy_seed':spec['policy_seed']})
        if len(slots)!=2568:
            raise ValueError('Cumulative AC1 rows were not correctly separated from ZIP replay members')
        exact=Counter(r['source_SHA256'] for r in sources); traj=Counter(r['known_trajectory_SHA256'] for r in sources if r['known_trajectory_SHA256'])
        for r in sources:
            r['duplicate']=exact[r['source_SHA256']]>1 or traj[r['known_trajectory_SHA256']]>1
        groups=defaultdict(list)
        for r in sources:
            if r['cohort'] in ('value','combo') and not r['duplicate']:
                groups[r['cohort'],r['opponent_id'],r['candidate_seat']].append(r)
        picked=[]
        for k,rows in sorted(groups.items()):
            ordered=sorted(rows,key=lambda r:priority('A-loss-dev:2026112410:'+r['source_SHA256']))
            picked.extend(ordered[:cfg['development_split'][f'{k[0]}_per_opponent_seat']])
        if len(picked)!=cfg['development_split']['BO3']:
            raise ValueError('Balanced dev sample was not available after deduplication')
        target=LOSS/'REPLAY_INVENTORY.json'; dev=LOSS/'DEVELOPMENT_SOURCES.json'
        totals={'BO3':len(sources),'cohort_outcomes':{k:dict(v) for k,v in cohort_count.items()},
            'exact_duplicate_slots':sum(n for n in exact.values() if n>1),'known_canonical_slots':sum(traj.values()),
            'canonical_duplicate_slots':sum(n for n in traj.values() if n>1),
            'prior_HS4_component_training_sources':sum(bool(r['used_by_HS4_component_training']) for r in sources),
            'training_overlap_basis':'Schedules evaluated after A sealed. SHA-256 checks for prior HS4 fit reuse; A latest PPO opponent/deck exposure tracked separately. Exact predecessor learner trajectory reuse unproven where hashes unavailable.'}
        atomic_json(target,{'at':utcnow(),'protocol':h['protocol'],'totals':totals,'opponents':opponent_meta,'schedule_policy_seeds':schedule_binding,'sources':sources})
        atomic_json(dev,{'at':utcnow(),'inventory':ref(target),'subjects':picked,
                         'archives':[item for k in ('combo','value') for item in manifest['source_archives'][k]]})
        used=state['budget_used']; used['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        used['new_workspace_artifacts_gib']+=(target.stat().st_size+dev.stat().st_size)/2**30
        h.update(status='screen_admitted',inventory=ref(target),development_sources=ref(dev))
        state.update(current_phase='HS4_LOSSES_SCREEN_ADMITTED',next_action='Screen fixed legal alternatives and matched outcome controls')
        save(state); print(json.dumps(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('mode',choices=('register','inventory')); p.add_argument('--goal-created',type=int)
    args=p.parse_args()
    register(args.goal_created) if args.mode=='register' else inventory()
