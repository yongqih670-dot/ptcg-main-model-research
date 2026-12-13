"""Run the prospective split-KO mechanism screen on the independent DH6 survey."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import compare, components, eligible
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import STUDY
from scripts.target_selection_control import publish


def freeze():
    s=read_json(ROOT/'research/autonomy/state.json')
    p=s['forward_phases']['DH6']
    plan=read_json(verify(p['protocol']))
    fixture=STUDY/'SPLIT_KO_OLD_FIXTURE.json'
    archived=read_json(fixture)
    if len(archived['pairs'])!=3 or any(pair['base']['prizes_taken']!=2 or pair['split']['prizes_taken']!=4
                                      for pair in archived['pairs']):
        raise ValueError('The known over-allocation mechanism did not reproduce natively')
    dump=STUDY/'SPLIT_KO_MECHANICS_BINDING.json'
    if dump.exists():
        raise FileExistsError(dump)
    atomic_json(dump,{'at':utcnow(),'phase':p['protocol'],'precision':p['precision_review'],
        'survey':p['intake_binding'],'historical_fixture':ref(fixture),
        'calibration_protocol':plan['calibration_protocol'],
        'runtime':[ref(ROOT/f) for f in ('ptcg_lab/damage_counter_plan.py','scripts/damage_counter_mechanics.py',
                   'scripts/damage_counter_mechanics_control.py')],
        'mechanism':'Too many counters on one threatened Pokemon can waste a second legal knockout. Screen only the earliest native damage-counter prompt within each effect. Public eligibility requires two different visible opposing Pokemon whose current HP can be reduced to zero within the remaining counters. Native immediate outcomes decide legal KO and prizes.',
        'sample':'Read all 64 independently generated survey sources. Deterministically select one eligible effect per full BO3 by exogenous task seed, irrespective of fact outcome or any simulation. Record all empty sources.',
        'rules':'Estimate frequency and fixed public allocation mechanics. Two public worlds per candidate, paired with same native future reset. Use the frozen DH1 continuation on both sides, only the split moves under the same effect can change. Terminate the mechanical window at the following ordinary selection or actor boundary; stop and record unresolved take-prize status. Keep worsening and tied cases.',
        'independent_terminal_followup':'The survey is development. Require support across opponents and physical seats with a sufficient actual frequency of corrected allocations before obtaining supervised labels. The primary training floor remains at least 12 distinct supporting source BO3, plus independent usability and downstream practical gain. If strict split eligibility is sparse, use a fresh developmental screen of at most two additional 192-BO3 source batches, frozen before opening, only if its estimated exposure can reach the floor. Broader one-target completion is a different hypothesis and may only advance with separate native evidence.',
        'scope':'Do not train from this short-window mechanical outcome. Formal gains require an independent terminal action holdout and subsequent independently frozen formal BO3.',
        'limit_seconds':1800,'worlds':2})
    print(ref(dump),flush=True)


def run():
    started=time.monotonic()
    with exclusive(LOCK):
        s=state_for_study()
        p=s['forward_phases']['DH6']
        if p['status']!='intake_complete':
            raise ValueError('The complete original 64-BO3 survey is required')
        path=STUDY/'SPLIT_KO_MECHANICS_BINDING.json'
        bound=read_json(path)
        survey=read_json(verify(p['intake_review']))
        if survey['binding']!=bound['survey'] or len(survey['root_sampling'])!=64:
            raise ValueError('Mechanics source roster does not match its prespecified intake')
        for r in bound['runtime']:
            verify(r)
        limit=bound['limit_seconds']
        budget=authorize(s,1,limit)
        run_id=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-damage-mechanics_'+uuid4().hex[:6]
        out=ROOT/'runs'/run_id
        out.mkdir()
        journal=out/'MECHANICS.jsonl'
        identity={'run_id':run_id,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
                  'job_kind':'DH6_split_mechanics','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        row={'run_id':run_id}
        p['runs'].append(row)
        contract=ref(path)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'mechanics':contract,'budget':budget})
        s['budget_used']['executed_research_experiments']+=1
        s['research_stage']['regular_raw_runs']+=1
        s.update(active_job=identity,active_run_id=run_id)
        publish(s,p,'split_mechanics_active','Audit prospective native split-KO opportunity and effect')
        failure=None
        try:
            runtime,engine,prior=components(read_json(verify(bound['calibration_protocol'])))
            rows=[]
            for item in survey['root_sampling']:
                if time.monotonic()-started>=limit-30:
                    raise TimeoutError('Native mechanics screen hit its fixed deadline')
                with gzip.open(verify(item['source']),'rt',encoding='utf-8') as stream:
                    episode=json.load(stream)
                result=eligible(episode,item['task'],engine.cards)
                spot=result['representative']
                branch=compare(item['source'],item['task'],spot['step'],runtime,engine,prior,bound['worlds']) if spot else None
                measured={'task':item['task'],'source':item['source'],'source_trace_sha256':item['source_trace_sha256'],
                          **result,'paired_effect':branch}
                append_series(journal,measured)
                rows.append(measured)
            total=Counter()
            gains=Counter()
            for r in rows:
                total['all_eligible_effects']+=r['eligible_effects']
                if not r['eligible_effects']:
                    total['no_effect_BO3']+=1
                    continue
                total['eligible_BO3']+=1
                pair=r['paired_effect'].get('pairs') or []
                differences=[w['split']['prizes_taken']-w['base']['prizes_taken'] for w in pair if 'base' in w and all(
                    x['pending_boundary']!='step_cap'
                    and (not x['knocked_out_targets'] or x['prizes_taken']>0 or x['terminal']>=0)
                    for x in (w['base'],w['split']))]
                if len(differences)!=bound['worlds']:
                    total['unavailable_or_incomplete_BO3']+=1
                    continue
                total['covered_BO3']+=1
                tag='positive' if min(differences)>0 else 'negative' if max(differences)<0 else 'tied' if not any(differences) else 'mixed'
                gains[tag]+=1
            result=STUDY/'SPLIT_KO_MECHANICS_RESULT.json'
            atomic_json(result,{'at':utcnow(),'binding':contract,'intake':p['intake_review'],'source_BO3':len(rows),'journal':ref(journal),
                'coverage':dict(total),'prize_difference_categories':dict(gains),'terminal_training_labels':0,
                'elapsed_seconds':time.monotonic()-started})
            p['mechanics_review']=row['result']=ref(result)
            print({'artifact':p['mechanics_review'],'coverage':dict(total),'prize_difference_categories':dict(gains)},flush=True)
        except Exception as exc:
            failure=str(exc)
        finally:
            spent=time.monotonic()-started
            proof=out/'attempts.json'
            atomic_json(proof,[{'status':'failed' if failure else 'complete','counted_execution_seconds':spent,'failure':failure}])
            row['attempt']=ref(proof)
            s['budget_used']['cpu_job_wall_hours']+=spent/3600
            s['budget_used']['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in out.rglob('*') if f.is_file())
                +(verify(row['result']).stat().st_size+path.stat().st_size if 'result' in row else 0))/GIB
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Mechanics job lost its own identity')
            s.update(active_job=None,active_run_id=None,last_run_id=run_id)
            publish(s,p,'split_mechanics_failed' if failure else 'split_mechanics_complete',
                    'Review mechanism coverage or freeze the next supported source study')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('mode',choices=('freeze','run'))
    freeze() if a.parse_args().mode=='freeze' else run()
