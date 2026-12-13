"""Freeze a fresh seat-balanced test of one public attack replacement."""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_history import ATTACK,load,publish
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_value_control import LOCK,dispatch,original_archive

SOURCE='scripts/hs4_attack_source.py'
PAIRS='scripts/hs4_attack_worker.py'
REPORT='scripts/hs4_attack_report.py'
ARCHIVE_FINGERPRINTS=ATTACK/'ARCHIVE_FINGERPRINTS.json'


def register():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='history_archived':
            raise ValueError('Historical attack proof must be sealed before source generation')
        cfg=read_json(verify(phase['history_protocol'])); history=read_json(verify(phase['history']))
        if (history['BO3']!=31 or history['roots']!=36 or history['fresh_BO3_opened'] or
                history['A_damage_KO_and_prize_agreement']<.8*history['roots']):
            raise ValueError('Historical mechanics audit fails its source and boundary checks')
        template=read_json(verify(cfg['fresh_schedule']))
        schedule=ATTACK/'FRESH_A_SCHEDULE.json'; target=ATTACK/'PREREGISTRATION.json'
        source_count=1024
        atomic_json(schedule,{**template,'at':utcnow(),'source_BO3':source_count,'policy_seed':20261124901,
            'opponents':[{**opp,'BO3':128} for opp in template['opponents']],
            'intended_scope':'New source games for the public attack replacement, generated after protocol freeze.'})
        runtime={'source_seconds':16200,'holdout_seconds':6500,'source_download_seconds':2400,
                 'exclude_seconds':1200}
        atomic_json(target,{**{k:cfg[k] for k in ('card_metadata','response_model','source_roster','repair_protocol',
                            'base_diagnostic_protocol','exclusion_index','prior_inventory')},
            'at':utcnow(),'authority':phase['authority'],'history':phase['history'],'history_protocol':phase['history_protocol'],
            'fresh_schedule':ref(schedule),'runtime':runtime,
            'runtime_bindings':[ref(ROOT/name) for name in (SOURCE,'scripts/hs4_pressure_source.py',
                'ptcg_lab/hs4_attack.py','ptcg_lab/hs4_replay_audit.py','scripts/hs4_boss_worker.py',
                'scripts/hs4_value_control.py','scripts/pb2_hdd4_artifact_job.py')],
            'candidate':'Freeze A. Only in main 1-of-1 legal choice that A greedily ends or chooses a lower listed-damage attack, replace with the legal highest listed damage crossing opposing active HP. Stable tie uses the same legal option ordering as in the original audit. The proposed action uses current actor-visible state only. The strict native KO is a diagnostic label, including when a listed threshold overstates damage.',
            'development':{'sources':source_count,'opponent_seat_BO3':64,'max_roots':128,
                'selection':'All complete BO3 are enumerated and deduplicated before scoring. Retain the first matching main risk decision per turn and hash-select one authentic opportunity per BO3. When >128 sources trigger, deterministic opponent-by-seat round-robin hashed sampling. Neither factual outcomes nor paired simulation selects roots or actions. Keep token-missing eligible roots in the denominator.',
                'volume_basis':'31/512 archived replay BO3 triggered, giving about 62 sources at the observed frequency. Lock a 1024-source schedule to cover 8 frozen opponents and both candidate seats. Continue to the fixed N, regardless of effect, support or intermediate match results.',
                'estimated_roots_at_archive_rate':source_count*31/512,'root_seed':20261124902},
            'native':{'mechanics_worlds':8,'terminal_worlds':8,'mechanics_actions':64,'terminal_step_limit':1536,
                'terminal_turn_limit':36,'mechanics_seed':20261124903,'terminal_seed':20261124904,
                'rules':'Mechanics and terminal scoring use independent public repaired prior draws, excluding actual hidden opponent hand and future cards. Both arms share each world and RNG. For mechanics record signed target HP deltas, confirmed lethal active discard, and prizes. Terminal scoring advances a clone of frozen A on the remainder of its current turn, then uses the same evaluator in paired branches. Use old response and rules in equal world budgets.'},
            'analysis':{'bootstrap_seed':20261124905,'bootstrap_replicates':20000,'min_trigger_source_BO3':35,
                'min_robust_KO_source_BO3':25,'min_opponents':4,'min_per_seat':8,'min_native_coverage':.8,
                'min_terminal_pair_coverage':.8,'minimum_gain':.025,'robust_mechanics_min_worlds':7,
                'gate':'Intent-to-treat on all sampled public triggers, including native misses. Robust KO means the alternative knocks out the originally active target and A does not in at least 7 of 8 independently sampled mechanics worlds. Require at least 25 BO3 with robust native KO, at least 4 opponents and 8 robust sources on each seat. On simulated game terminal score require at least +2.5 pp against A and positive conservative censoring-inclusive 95% lower clustered by whole source BO3 within opponent and seat. Require both responder point estimates >0, valid/dedup and coverage gates. Strict-KO subgroup and prize advantage are descriptive.'},
            'validation_if_development_passes':{'distinct_fresh_sources':1024,'sources_per_opponent_seat':64,
                'policy_seed':20261124911,'root_seed':20261124912,'mechanics_seed':20261124913,'terminal_seed':20261124914,
                'bootstrap_seed':20261124915,'require_same_unmodified_gates':True,
                'arms':['frozen_A','frozen_A_with_only_attack_rule'],'candidate_scope':'Exactly the frozen public rule already tested. No parameter selection or training with either new source. Read no data before both agent identities and the validation protocol are sealed.'},
            'formal_if_independent_validation_passes':{'BO3_per_arm':1640,'arms':['frozen_A','attack_rule'],
                'minimum_weighted_gain':.05,'CI95_lower_strictly_positive':True,'seats_balanced':True,
                'note':'Fresh official native environments, policy seeds frozen, native starts not assumed paired. Reuse 8 frozen counterpart policies and roster weights. Save trigger/change rates, invalid/fallback counts and runtime.'}})
        budget_path=AUTONOMY/'policy.json'; policy=read_json(budget_path); budget=policy['budget']; used=state['budget_used']
        before={k:budget[k] for k in ('cpu_job_wall_hours_max','executed_research_experiments_max')}
        protected=budget['cpu_job_wall_hours_reserved_final']
        gross_seconds=runtime['source_seconds']+runtime['holdout_seconds']+runtime['exclude_seconds']+180
        cpu_ceiling=used['cpu_job_wall_hours']+protected+gross_seconds/3600
        new_cpu=max(before['cpu_job_wall_hours_max'],round(cpu_ceiling+.05,2))
        reserved_raw=policy['stopping']['new_raw_research_runs_reserved_final']
        new_raw=max(before['executed_research_experiments_max'],used['executed_research_experiments']+reserved_raw+2)
        changes={'cpu_job_wall_hours_max':new_cpu,'executed_research_experiments_max':new_raw}
        receipt=ATTACK/'DEVELOPMENT_BUDGET.json'
        atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'protocol':ref(target),'before':before,'after':changes,
            'project_used_before':used,'protected_CPU_hours':protected,'protected_raws':reserved_raw,
            'basis':'Observed 384-source run took 3,734.469 s with two workers. Scale to 1,024, add 30% and reserve verified transfer/finishing time. One serial CPU native pairing ticket and a capped offline archive check. Only these two new development raws authorized now.',
            'new_development_upper_seconds':gross_seconds})
        budget.update(changes); atomic_json(budget_path,policy)
        phase.update(status='source_admitted',protocol=ref(target),fixture=phase['history'],budget=ref(receipt))
        publish(state,'SOURCE_ADMITTED','Generate the fixed seat-balanced frozen-A source cohort',started,[schedule,target,receipt])
        print(json.dumps({'preregistration':ref(target),'history':phase['history'],'source_BO3':source_count,'budget':changes}),flush=True)


def prepare_archive_fingerprints():
    """Finish old replay indexing after the owned source worker has exited."""
    started=time.monotonic()
    state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases']['HS4']['attack']
    if state['controller_thread_id']!=OWNER or phase['status'] not in ('source_active','source_archived'):
        raise ValueError('Only the sole attack controller may prepare archive fingerprints')
    run=ROOT/'runs'/phase['runs']['source']; handle=read_json(run/'remote-job.json')
    terminal=read_json(run/'remote-terminal.json'); properties=terminal['properties']
    if (not terminal['terminal'] or properties['InvocationID']!=handle['invocation_id'] or
            properties['ExecMainStartTimestampMonotonic']!=handle['start_monotonic']
            or properties['Result']!='success' or properties['ExecMainStatus']!='0'):
        raise ValueError('Wait until the owned remote worker has exited successfully')
    cfg=read_json(verify(phase['protocol'])); old=read_json(verify(cfg['prior_inventory']))
    previous=state['forward_phases']['HS4']['losses']; base=read_json(verify(previous['original_screen_protocol']))
    manifest=read_json(verify(base['inventory_manifest']))
    all_refs={x['path']:{k:x[k] for k in ('path','sha256')}
              for items in manifest['source_archives'].values() for x in items}
    known={row['source_SHA256']:row['known_trajectory_SHA256'] for row in old['sources'] if row['known_trajectory_SHA256']}
    missing=[row for row in old['sources'] if row['source_SHA256'] not in known]
    if ARCHIVE_FINGERPRINTS.exists():
        raise FileExistsError(ARCHIVE_FINGERPRINTS)
    with ExitStack() as stack:
        archives={name:stack.enter_context(ZipFile(verify(all_refs[name]))) for name in sorted({row['archive'] for row in missing})}
        for count,row in enumerate(missing,1):
            if time.monotonic()-started>=cfg['runtime']['exclude_seconds']:
                raise TimeoutError('Historical fingerprint completion reached its hard ceiling')
            digest,episode=source_episode([archives[row['archive']]],row)
            if digest!=row['source_SHA256']:
                raise ValueError('Archived replay SHA differs from the sealed archive inventory')
            aligned,_=extract_aligned(episode,digest,native_archive=True)
            known[digest]=trajectory_sha(aligned)
            if count in (1,len(missing)) or count%64==0:
                print(json.dumps({'filled_old_fingerprints':count,'total_missing':len(missing)}),flush=True)
    if len(known)!=old['totals']['BO3']:
        raise ValueError('Full archive fingerprint inventory is incomplete')
    atomic_json(ARCHIVE_FINGERPRINTS,{'at':utcnow(),'old_source_inventory':cfg['prior_inventory'],'old_archive_count':len(known),
        'source_run_proven_terminal':ref(run/'remote-terminal.json'),'canonical_completed':len(missing),
        'canonical_duplicate_slots':len(known)-len(set(known.values())),'keys':sorted(set(known)|set(known.values())),
        'CPU_seconds':time.monotonic()-started,'fresh_source_replays_opened':0})
    print(json.dumps({'old_archive_fingerprints':ref(ARCHIVE_FINGERPRINTS),'total_prior_BO3':len(known)}),flush=True)


def exclusions():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='source_archived':
            raise ValueError('Expect fresh sources archived and no paired scoring started')
        cfg=read_json(verify(phase['protocol'])); used=state['budget_used']
        old=read_json(verify(cfg['prior_inventory'])); prior=read_json(verify(cfg['exclusion_index']))
        old_check=ref(ARCHIVE_FINGERPRINTS); fingerprint=read_json(verify(old_check))
        if (fingerprint['old_source_inventory']!=cfg['prior_inventory'] or fingerprint['fresh_source_replays_opened']
                or fingerprint['old_archive_count']!=old['totals']['BO3']
                or fingerprint['source_run_proven_terminal']!=ref(ROOT/'runs'/phase['runs']['source']/'remote-terminal.json')):
            raise ValueError('Full archive fingerprint inventory is incomplete')
        manifest=read_json(verify(phase['source_metrics'])); fresh_manifest=read_json(verify(manifest['slot_manifest']))
        fresh=read_json(verify(cfg['fresh_schedule']))
        seats=Counter((r['opponent_id'],r['candidate_seat']) for r in fresh_manifest['subjects'])
        expected={(opp['opponent_id'],seat):64 for opp in fresh['opponents'] for seat in (0,1)}
        if (not manifest['fresh_sources_only'] or manifest['formal_BO3'] or manifest['source_BO3']!=cfg['development']['sources']
                or seats!=expected or fresh_manifest['schedule']!=cfg['fresh_schedule'] or not fresh_manifest['all_episodes_verified_normal_complete']):
            raise ValueError('Fresh source roster differs from the preregistered seat schedule')
        archive=original_archive(phase['runs']['source'])
        target=ATTACK/'FULL_EXCLUSIONS.json'; runtime=ATTACK/'PAIRED_ADMISSION.json'
        fixture=ref(ATTACK/'VERIFIED_PAIRED_ENGINEERING_FIXTURE.json'); engineering=read_json(verify(fixture))
        correction=ref(ATTACK/'VERIFIED_HISTORY_RESULTS.json'); recount=read_json(verify(correction))
        prefix=read_json(verify(recount['prefix_only_result']))
        history_report=ref(ATTACK/'NATIVE_ATTACK_HISTORY.md')
        hits=ref(ATTACK/'HISTORY_NATIVE_HIT_EVIDENCE.json'); native_hits=read_json(verify(hits))
        bindings=[ref(ROOT/file) for file in (PAIRS,REPORT)]
        if ([engineering['worker'],engineering['report']]!=bindings or not engineering['A_parity_calls']
                or engineering['mechanical_worlds']!=cfg['native']['mechanics_worlds']
                or recount['original_history']!=phase['history'] or recount['BO3']!=31 or recount['roots']!=36
                or recount['runtime']!=engineering['damage_runtime']
                or native_hits['verified_native_routes']!=correction or len(native_hits['rows'])!=36):
            raise ValueError('The engineering replay used different scoring or analysis code')
        verify(recount['runtime']); verify(recount['source_journal'])
        atomic_json(target,{'at':utcnow(),'preexisting_exclusion':cfg['exclusion_index'],'prior_inventory':cfg['prior_inventory'],
            'prior_archive_receipt':old_check,'canonical_completed':fingerprint['canonical_completed'],
            'known_all':fingerprint['old_archive_count'],'canonical_duplicate_slots':fingerprint['canonical_duplicate_slots'],
            'keys':sorted(set(prior['keys'])|set(fingerprint['keys']))})
        atomic_json(runtime,{'at':utcnow(),'protocol':phase['protocol'],'full_exclusions':ref(target),'source_archive':archive,
            'source_manifest':manifest['slot_manifest'],'historical_engineering_fixture':fixture,
            'corrected_history':correction,'history_report':history_report,'historical_first_hit_witnesses':hits,
            'runtime_bindings':[*bindings,recount['runtime'],prefix['runtime']],
            'frozen_estimator':'Weight each opponent-seat by its frozen roster mass and the empirical trigger proportion in the whole scheduled cell. Score all selected public triggers. Resample entire source BO3 within cells, and for the conservative lower and upper put every unresolved alternative or A outcome at its respective worst or best possible game score. Keep the terminal-complete point estimate separate.'})
        previous_fixtures=[ATTACK/name for name in ('PAIRED_ENGINEERING_FIXTURE.json','CORRECTED_PAIRED_ENGINEERING_FIXTURE.json')]
        used['cpu_job_wall_hours']+=(engineering['CPU_seconds']+recount['CPU_seconds']+prefix['CPU_seconds']+native_hits['CPU_seconds']+
            fingerprint['CPU_seconds']+
            sum(read_json(path)['CPU_seconds'] for path in previous_fixtures))/3600
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in
            (*previous_fixtures,verify(fixture),verify(correction),verify(recount['source_journal']),
             verify(recount['prefix_only_result']),verify(prefix['source_journal']),verify(history_report),verify(hits),
             ARCHIVE_FINGERPRINTS,
             ATTACK/'NATIVE_ATTACK_HISTORY_PREFIX_DRAFT.md'))/2**30
        used['raw_replay_download_gib']+=archive['bytes']/2**30
        phase.update(status='holdout_admitted',fresh_source_archive=archive,full_exclusions=ref(target),paired_admission=ref(runtime),
                     corrected_history=correction,history_report=history_report)
        publish(state,'HOLDOUT_ADMITTED','Run the fixed new-source native pair and no adaptive expansion',started,[target,runtime])
        print(json.dumps({'exclusions':ref(target),'paired_admission':ref(runtime),'sources':manifest['source_BO3']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('register','source','prepare-exclusions','exclusions','holdout'))
    mode=parser.parse_args().mode
    if mode=='register':
        register()
    elif mode=='prepare-exclusions':
        prepare_archive_fingerprints()
    elif mode=='exclusions':
        exclusions()
    else:
        dispatch(mode,family='attack',directory=ATTACK,worker=SOURCE if mode=='source' else PAIRS)
