"""Sensitivity analysis of already sealed, same-world legal prefix interventions."""
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_retaliation_control import AUDIT
from scripts.hs4_retaliation_report import identity
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK,idle


def summarize(root):
    exact=root.get('anchored',{}).get('exact',[])
    for item in exact:
        teacher=item['teacher']; first=teacher.get('first'); old=item['old']; patched=item['first_divergence_rescue']
        if first is None or old is None or patched is None:
            continue
        # Index zero cannot replace an unexamined defending-side choice as part of the prefix.
        labels=['all_verified_prefixes','first_decision_only' if first['index']==0 else 'later_prefix']
        if teacher['status']!='matched':
            labels.append('eventual_replay_divergence')
        yield labels, old>0,patched>0,root['weight']/root['audit_inclusion_probability']/len(exact)


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); idle(s); phase=s['forward_phases']['HS4']['retaliation']
        if phase['status']!='closed_no_admitted_component' or 'prefix_sensitivity' in phase:
            raise ValueError('Sensitivity analysis expects the original sealed negative audit')
        cfg=read_json(verify(phase['protocol'])); dev=read_json(verify(phase['development_metrics'])); primary=verify(phase['analysis'])
        population=read_json(verify(cfg['historical_population']))['data']
        audit={identity(row):row for row in map(json.loads,verify(dev['source_journal']).read_bytes().splitlines())}
        blocks=[]; case_counts=Counter(); unique=defaultdict(set); strata=defaultdict(list)
        for i,row in enumerate(population):
            strata[row['domain'],row['opponent_id'],row['candidate_seat']].append(i)
            block=defaultdict(lambda:np.zeros(3))
            for root in audit.get(identity(row),{}).get('roots',[]):
                for labels,old,new,w in summarize(root):
                    for domain in ('all',row['domain']):
                        for kind in ('all_classes',root['class']):
                            for label in labels:
                                k='/'.join((domain,kind,label))
                                block[k]+=w*np.array([old,new,1.]); case_counts[k]+=1; unique[k].add(identity(row))
            blocks.append(block)
        tags=sorted(case_counts); packs=np.asarray([[b.get(tag,np.zeros(3)) for tag in tags] for b in blocks])
        total=np.zeros((len(tags),3)); n=cfg['decision']['bootstrap_replicates']; sim=np.zeros((n,len(tags),3))
        rng=np.random.default_rng(cfg['decision']['bootstrap_seed']+1)
        weights=read_json(verify(cfg['source_roster']))['opponent_weights']
        for (_,opponent,_),slots in sorted(strata.items()):
            count=len(slots); weight=weights[opponent]/(2*count); values=packs[slots].reshape(count,-1)
            total+=weight*values.sum(axis=0).reshape(len(tags),3)
            sim+=weight*(rng.multinomial(count,[1/count]*count,size=n)@values).reshape(n,len(tags),3)
        report={}
        with np.errstate(divide='ignore',invalid='ignore'):
            for i,k in enumerate(tags):
                a,b,d=total[i]; x,y,z=sim[:,i].T; gains=(y-x)/z; gains=gains[np.isfinite(gains)]
                report[k]={'whole_source_BO3':len(unique[k]),'paired_worlds':case_counts[k],'old':float(a/d),'intervention':float(b/d),
                    'paired_delta':float((b-a)/d),'CI95':np.quantile(gains,[.025,.975]).tolist()}
        path=AUDIT/'PREFIX_SENSITIVITY.json'
        atomic_json(path,{'at':utcnow(),'primary_audit':ref(primary),'worker_journal':dev['source_journal'],
            'scope':'Secondary analysis of already recorded counterfactuals using a verified legal factual prefix. Index zero isolates the opponent first decision. Later-prefix intervention can also replace preceding defender choices. Remainder is old policy in both paths, identical initial world and seed. Eventual factual replay may diverge after materialized randomness. These estimates neither revise the original gate nor use fresh holdout data.',
            'reports':report,'script':ref(Path(__file__).resolve())})
        phase['prefix_sensitivity']=ref(path)
        s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        s['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/2**30
        save(s)
        print(json.dumps({'path':ref(path),'primary_slices':{k:report[k] for k in report if k.startswith('all/miss/')}}),flush=True)


if __name__=='__main__':
    main()
