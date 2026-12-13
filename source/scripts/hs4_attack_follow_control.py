"""Freeze and account the follow-up to the paired attack study."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle,original_archive

FOLLOW=BASE/'attack-followup-20261124'


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['attackfollow']


def publish(state,stage,step,start,files):
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_ATTACKFOLLOW_'+stage,next_action=step)
    save(state)


def register(goal_created):
    began=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); idle(s); h=s['forward_phases']['HS4']; previous=h['attack']
        if ('attackfollow' in h or previous['goal']['status']!='complete'
                or previous['status']!='closed_development_not_admitted'):
            raise ValueError('The original failed attack experiment must be sealed first')
        attack=read_json(verify(previous['protocol'])); metrics=read_json(verify(previous['holdout_metrics']))
        result=read_json(verify(previous['development_result'])); verify(previous['closure'])
        archive=original_archive(previous['runs']['source'])
        if (not metrics['complete'] or result['passed'] or result['source_BO3']!=1024
                or result['paired_BO3']!=68 or result['duplicate_BO3']):
            raise ValueError('Prior opened archive differs from the authorized follow-up')
        FOLLOW.mkdir()
        auth=FOLLOW/'AUTHORITY.json'; config=FOLLOW/'DEVELOPMENT_PROTOCOL.json'
        atomic_json(auth,{'at':utcnow(),'thread_id':OWNER,'goal_created':goal_created,'prior_closure':previous['closure'],
            'direct_user_scope':'Public-data conditions for attacking; causal trace and separate promotion/retaliation/prize/setup. Fixed independently generated validation; only a single supported repair; official comparison gated on validation.'})
        atomic_json(config,{**{key:attack[key] for key in ('card_metadata','response_model','source_roster','repair_protocol',
            'base_diagnostic_protocol','fresh_schedule','native')},'at':utcnow(),'authority':ref(auth),'development_scope':'Previously opened 68 whole-source BO3. No validation credit.',
            'previous_protocol':previous['protocol'],'source_archive':archive,'panel':metrics['fixed_panel'],
            'original_pairs':metrics['pair_journal'],'previous_census':metrics['source_census'],'previous_exclusions':previous['full_exclusions'],
            'prior_result':previous['development_result'],'source_metrics':previous['source_metrics'],'roots':68,'worlds':8,
            'arms':{'rule_rule':'Rule forced promotion and rule opponent response, existing post-response rule rollout.',
                'old_old':'Old forced promotion and old opponent response, existing post-response rule rollout.',
                'old_rule':'Only forced opponent promotion uses old policy.',
                'rule_old':'Only other opponent actions until opponent-turn boundary use old policy.',
                'rule_rule_A':'As rule_rule, with frozen A on its following own turn.',
                'old_old_A':'As old_old, with frozen A on its following own turn.'},
            'promotion':'Opponent TO_ACTIVE while the active slot is empty, within the same opponent policy window as the original rollout. Record the first activation that replaces the attacked front. Other opponent decisions during their early action window form the response factor.',
            'own_followup':'On the next own turn switch the own rollout component to frozen A; carry a private clone of its recurrent state, updating it on its intervening actor-visible forced prompts while retaining the original selected continuation action there. Common rule suffix everywhere after.',
            'root_and_randomness':'Exact public root and identical eight prior terminal-scoring worlds/seeds. Diagonal arms must reproduce prior terminal scores and net-prize windows before admitting any mechanism contrast. Shared root RNG does not imply aligned downstream draws after different route lengths.',
            'timeline':'Record root and first main prompt per turn, mandatory activations, first divergence on identical opponent input, opponent attacks and legal attacks at entry, board/resource changes, net prize deltas at each of the first three turns, and terminal WDL. Keep capped rolls. KO/log claims require transition evidence.',
            'analysis':{'seed':20261124941,'bootstrap':10000,
                'causal_contrasts':'Promotion main effect and nonpromotion response main effect use the equally weighted 2x2 intervention. Keep their interaction separate. Own-next-turn policy is a sensitivity contrast on both diagonals. All are effects on the attack-minus-A difference.',
                'public_candidates_budget':3,'minimum_unique_changed_sources':18,'minimum_opponents':4,'minimum_each_seat':5,
                'validation_gain_threshold':.025,'formal_gain_threshold':.05},
            'runtime':{'local_census_seconds':120,'local_routes_seconds':2100}})
        h['attackfollow']={'status':'registered','protocol':ref(config),'authority':ref(auth),'runs':{},
            'goal':{'status':'active','thread_id':OWNER,'created_unix':goal_created},'baseline_budget_used':dict(s['budget_used'])}
        publish(s,'REGISTERED','Audit unopened route transitions using the prior opened whole-source pairs',began,[auth,config])
        print(json.dumps({'protocol':ref(config),'roots':68,'whole_sources':1024}),flush=True)


def census():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='registered':
            raise ValueError('Expected freshly registered follow-up')
        cfg=read_json(verify(p['protocol'])); roster=read_json(verify(cfg['source_roster']))
        rows=[json.loads(line) for line in verify(cfg['original_pairs']).read_bytes().splitlines()]
        fixed=read_json(verify(cfg['panel']))['subjects']
        if len(rows)!=68 or [r['source_SHA256'] for r in rows]!=[r['source_SHA256'] for r in fixed]:
            raise ValueError('Original pair sequence differs from the recorded fixed panel')
        by_judge={}; votes=Counter()
        for name in ('old_responder','rule_responder'):
            out=Counter()
            for row in rows:
                arms=row['banks'][name]
                for a,b in zip(arms['A'],arms['alternative'],strict=True):
                    out['worlds']+=1
                    if a['terminal_score'] is None or b['terminal_score'] is None:
                        out['censored']+=1
                        continue
                    early=b['windows'][0].get('own_net_prizes',0)-a['windows'][0].get('own_net_prizes',0)
                    retaliation=b['windows'][1].get('opp_net_prizes',0)-a['windows'][1].get('opp_net_prizes',0)
                    next_own=b['windows'][2].get('own_net_prizes',0)-a['windows'][2].get('own_net_prizes',0)
                    delta=b['terminal_score']-a['terminal_score']
                    out['own_current_prizes_delta']+=early; out['opp_next_prizes_delta']+=retaliation
                    out['own_following_prizes_delta']+=next_own
                    out['attack_gained_current_prize']+=early>0
                    out['attack_gained_current_prize_but_worse_terminal']+=early>0 and delta<0
                    out['extra_opp_prize_after_attack']+=retaliation>0
                    out['held_early_prize_lead']+=early+next_own-retaliation>0
                    out['positive_terminal']+=delta>0; out['negative_terminal']+=delta<0
            by_judge[name]=dict(out)
        for row in rows:
            a,b=(row['banks'][k] for k in ('old_responder','rule_responder'))
            for old_a,old_b,rule_a,rule_b in zip(a['A'],a['alternative'],b['A'],b['alternative'],strict=True):
                scores=[r['terminal_score'] for r in (old_a,old_b,rule_a,rule_b)]
                if None in scores:
                    votes['censored_same_world']+=1
                    continue
                oa,ob,ra,rb=scores
                votes['complete_same_world']+=1
                votes['scoring_delta_differs']+=ob-oa!=rb-ra
                votes['strict_opposite_change']+=(ob-oa)*(rb-ra)<0
                votes['only_A_terminal_outcome_changes']+=oa!=ra and ob==rb
                votes['only_attack_terminal_outcome_changes']+=ob!=rb and oa==ra
                votes['both_terminal_outcomes_change']+=ob!=rb and oa!=ra
        used=s['budget_used']; budget=read_json(AUTONOMY/'policy.json')['budget']
        if used['cpu_job_wall_hours']+cfg['runtime']['local_routes_seconds']/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']:
            raise ValueError('Local follow-up exceeds ordinary CPU headroom')
        target=FOLLOW/'ARCHIVED_PAIR_CENSUS.json'
        atomic_json(target,{'at':utcnow(),'protocol':p['protocol'],'sources':len(rows),'opponents':len(set(r['opponent_id'] for r in rows)),
            'seats':dict(Counter(r['candidate_seat'] for r in rows)),'per_judge_unweighted_world_counts':by_judge,
            'same_world_evaluator_differences':dict(votes),'why_routes_needed':'The original archive contains event summaries only. The original policy switch covers forced promotion as well as other early opposing actions. The own following turn previously used the rule rollout in both judges.'})
        p.update(status='routes_admitted',census=ref(target))
        publish(s,'ROUTES_ADMITTED','Run the six fixed native branches while preserving original diagonal parity',began,[target])
        print(json.dumps(read_json(target)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('register','census')); parser.add_argument('--goal-created',type=int)
    args=parser.parse_args()
    register(args.goal_created) if args.mode=='register' else census()
