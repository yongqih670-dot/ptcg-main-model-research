"""Admit one gust route and test its joint public-world effects."""
import argparse
import inspect
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_route_chain import STUDY,load,publish,rows
from scripts.hs4_value_control import LOCK
from scripts import hs4_joint_prize_analysis as analysis
from scripts import hs4_joint_prize_validation as validation


def register():
    began=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!='evidence_ready':
            raise ValueError('Full resource and legal-route evidence must be available')
        cfg=read_json(verify(p['protocol'])); evidence=read_json(verify(p['chain_evidence']))
        witnesses=[r for r in evidence['single_step_rescue_sources'] if any(
            w['family']=='gust' or w['family']=='switch_target' and any(
                a.get('target_side')==1 for a in w['factual']) for w in r['witnesses'])]
        if len(witnesses)<5 or {r['candidate_seat'] for r in witnesses}!={0,1}:
            raise ValueError('Lack repeated legal gust witnesses')
        file=STUDY/'GUST_SCREEN_PROTOCOL.json'; worker=ref(ROOT/'scripts/hs4_joint_prize_screen.py')
        atomic_json(file,{'audit_protocol':p['protocol'],'worker':worker,'seconds':5400,
            'response_factory':'ptcg_lab.hs4_gust_prize_response:GustPrizeResponse','search':cfg['fixed_retreat_search'],
            'mechanism':'Only choose a legal Boss Orders plus opposing bench target which a currently legal active attack can '
                'knock out using visible typed energy; then actually use that attack if present in the new native menu. '
                'Also correct an already-open opposing switch prompt for this same ready attack. '
                'Parent is the frozen retreat response. No other component or threshold changes.',
            'legal_witness_sources':[r['source_SHA256'] for r in witnesses],
            'admission':'The same public-root prize-recovery and selection-flip criterion inherited from joint development. '
                'One candidate only; reject if no jointly recovered factual positive or mean prize prediction does not improve.',
            'runtime':[worker,*cfg['runtime'],ref(ROOT/'ptcg_lab/hs4_gust_prize_response.py'),
                ref(ROOT/'scripts/hs4_route_chain_screen_control.py')]})
        policy=read_json(AUTONOMY/'policy.json'); used=s['budget_used']; cap=policy['budget']
        cap['cpu_job_wall_hours_max']=max(cap['cpu_job_wall_hours_max'],round(used['cpu_job_wall_hours']+cap['cpu_job_wall_hours_reserved_final']+1.6,2))
        cap['executed_research_experiments_max']=max(cap['executed_research_experiments_max'],
            used['executed_research_experiments']+policy['stopping']['new_raw_research_runs_reserved_final']+1)
        atomic_json(AUTONOMY/'policy.json',policy)
        p.update(status='screen_admitted',screen_protocol=ref(file))
        publish(s,p['status'],'Run the one evidence-supported gust mechanism on full public worlds',began,(file,))
        print(p['screen_protocol'],flush=True)


def report():
    analysis.STUDY=STUDY; analysis.load=load; analysis.publish=publish
    analysis.screen_result()


def freeze():
    validation.STUDY=STUDY; validation.load=load; validation.publish=publish
    source=inspect.getsource(validation.freeze_blind).replace("audit['inherited_gate']","audit['independent_gates']").replace(
        "s['forward_phases']['HS4']['residual_prize']","s['forward_phases']['HS4']['joint_prize']")
    scope=dict(validation.__dict__); exec(compile(source,str(Path(__file__)),'exec'),scope)
    scope['freeze_blind']()


def execute(mode):
    validation.STUDY=STUDY; validation.load=load; validation.publish=publish
    validation.run(mode)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('register','report','freeze-blind','blind-source','blind-pairs','score-blind'))
    mode=parser.parse_args().mode
    if mode=='register':
        register()
    elif mode=='report':
        report()
    elif mode=='freeze-blind':
        freeze()
    else:
        execute(mode)
