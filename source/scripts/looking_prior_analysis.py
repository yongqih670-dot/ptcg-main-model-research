"""Apply the original DH3 calibration gates to the new fixed source sample."""
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK
from scripts.looking_prior_control import STUDY,GIB,journals,publish,state_for_study
from scripts.panel_response_analysis import summarize


def review():
    started=time.monotonic()
    with exclusive(LOCK):
        state=state_for_study();h=state['forward_phases']['DH4']
        if h['status']!='blind_complete':raise ValueError('All preregistered independent slots must close before scoring')
        plan=read_json(verify(h['blind_binding'])); sources=read_json(verify(plan['schedule']));inputs,rows=journals(h,'blind')
        for item in [*plan['runtime'],*plan['unchanged_DH3_runtime']]:verify(item)
        if [row['task'] for row in rows]!=sources['tasks'] or set(sources['excluded_trace_sha256']).intersection(r['source_trace_sha256'] for r in rows):
            raise ValueError('Independent schedule, source identity or exclusion mismatch')
        counts=Counter((row['task']['opponent'],row['task']['seat']) for row in rows)
        if len(counts)!=16 or set(counts.values())!={plan['per_opponent_seat']}:raise ValueError('Opponent and seat strata are incomplete')
        result=summarize(rows,'blind'); panel=result['arms']['panel']; limits=plan['original_gates'];margin=limits['tolerance_absolute_probability']
        gates={'equivalence':bool(panel['bias'] and -margin<=panel['bias']['censoring_inclusive_95'][0] and panel['bias']['censoring_inclusive_95'][1]<=margin),
                'Brier_improvement_both':all(v and v['censoring_inclusive_95'][0]>0 for v in result['Brier_improvement_by_legacy'].values()),
                'positive_point_separation':panel['positive_minus_negative'] is not None and panel['positive_minus_negative']>0,
                'full_bank_source_coverage':panel['full_bank_source_count']/len(rows)>=limits['minimum_supported_source_fraction'],
                'native_terminal_coverage':bool(panel['terminal_audits_supported_root_denominator'] and panel['completed_terminal_audits']/panel['terminal_audits_supported_root_denominator']>=limits['minimum_observed_terminal_fraction']),
                'opponent_replay_parity':result['full_official_opponent_replay_BO3']==len(rows)}
        status='action_development_ready' if all(gates.values()) else 'closed_calibration_gate'
        artifact=STUDY/'FINAL_CALIBRATION.json'
        atomic_json(artifact,{'at':utcnow(),'binding':h['blind_binding'],'fixture':h['fixture'],'results':result,
            'frozen_DH3_gates':gates,'classification':status,'registered_independent_chunks':inputs,
            'root_failure_causes':result['unsupported_reasons'],'fresh_action_sources_opened':0,'training_steps':0,'formal_BO3':0})
        h['calibration']=ref(artifact);state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        state['budget_used']['new_workspace_artifacts_gib']+=artifact.stat().st_size/GIB
        publish(state,h,status,'Begin only the independently sourced action opportunity diagnostic' if all(gates.values()) else 'Archive the prespecified stopping result')
        print(json.dumps({'calibration':h['calibration'],'status':status,'gates':gates,'bias':panel['bias'],
                          'Brier_improvement':result['Brier_improvement_by_legacy']}),flush=True)


if __name__=='__main__':review()
