"""Bind every DH6 additional-prize source and the original exact score banks."""
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.damage_counter_expansion import collected,direction,ledger
from scripts.hs4_register import AUTONOMY,ref,verify

STUDY=AUTONOMY/'activations/DH6-split-ko-retrospective-20261205'
EXPECTED=((174,0,392),(353,3,236),(135,5,651),(236,12,168),
          (69,14,302),(270,15,194),(245,18,392),(28,22,333))


def relevant_ko(row, arm):
    pairs=row['paired_effect']['pairs']
    return [r[arm]['knocked_out_targets'] for r in pairs]


def exercise():
    s=read_json(AUTONOMY/'state.json')
    phase=s['forward_phases']['DH6']
    source=read_json(verify(phase['split_label_binding']))
    result=read_json(verify(phase['split_label_review']))
    if result['binding']!=phase['split_label_binding']:
        raise ValueError('Archived result mismatches the original label binding')
    labels={r['case']['slot']:r for r in result['case_metrics'] if r['case']['stratum']=='positive'}
    candidates=[r for r in source['candidates'] if r['stratum']=='positive']
    got=[(r['task']['id'],r['slot'],r['step']) for r in candidates]
    if got!=list(EXPECTED):
        raise ValueError('The original eight positive mechanical source IDs or slots changed')
    bank_refs={}
    for chunk in result['run_receipts']:
        for receipt in read_json(verify(chunk))['receipts']:
            bank_ref=read_json(verify(receipt))['world_bank_receipt']
            if bank_ref is None:
                continue
            banks=ledger(bank_ref)
            case=banks[0]['case']
            if case['stratum']!='positive':
                continue
            if any(a['case']!=case for a in banks) or case['slot'] in bank_refs:
                raise ValueError('An old bank merges different sources or repeats a slot')
            if {(a['hand'],a['batch'],len(a['paired_worlds'])) for a in banks}!={
                    (hand,number,32) for hand in ('factual','compatible') for number in (0,1)}:
                raise ValueError('Original expected banks do not contain 64 worlds per hand')
            seeds={v['seed'] for row in banks for v in row['paired_worlds']}
            if len(seeds)!=128 or any(len(v['arms'])!=2 for row in banks for v in row['paired_worlds']):
                raise ValueError('The bank is missing an arm or reuses a within-source world')
            bank_refs[case['slot']]=(case,bank_ref)
    expansion=collected(phase)
    by_trace={r['source_trace_sha256']:r for r in expansion}
    cases=[]
    for case in candidates:
        trace=case['source_trace_sha256']; row=by_trace[trace]
        bound,bank=bank_refs[case['slot']]
        if case!=bound or labels[case['slot']]['case']!=case or direction(row)!='positive':
            raise ValueError('Mismatch among source expansion, bank and label slot')
        raw=verify(case['source'])
        with gzip.open(raw,'rt',encoding='utf-8') as f:
            ep=json.load(f)
        root=ep['steps'][case['step']][case['task']['seat']]['observation']
        if root['select']['context']!=14 or not root.get('search_begin_input'):
            raise ValueError('The raw native root is unavailable')
        cases.append({'case':case,'world_bank':bank,'old_metrics':labels[case['slot']]['metrics'],
                      'observed_root':{'context':14,'turn':root['current']['turn'],'round':root['current']['round'],
                                       'counters':root['select']['remainDamageCounter']},
                      'mechanical_reference':{'baseline_KO':relevant_ko(row,'base'),'split_KO':relevant_ko(row,'split'),
                            'prizes_delta':[r['split']['prizes_taken']-r['base']['prizes_taken'] for r in row['paired_effect']['pairs']]}})
    controls=[{'task':r['task'],'source':r['source'],'source_trace_sha256':r['source_trace_sha256'],
               'step':r['representative']['step'],'baseline_KO':relevant_ko(r,'base'),'split_KO':relevant_ko(r,'split')}
              for r in expansion if direction(r)=='tied']
    if len(cases)!=8 or len(controls)!=58 or len({c['case']['source_trace_sha256'] for c in cases}|{
            r['source_trace_sha256'] for r in controls})!=66:
        raise ValueError('The reviewed sources differ from the complete 66-case discovery pool')
    STUDY.mkdir(exist_ok=True)
    dest=STUDY/'ORIGINAL_WORLD_ROSTER.json'
    if dest.exists():
        raise FileExistsError(dest)
    atomic_json(dest,{'at':utcnow(),'scope':'Retrospective development only. Eight fixed additional-prize cases and all 58 original immediate-prize ties. Unit is full source BO3.',
        'original_binding':phase['split_label_binding'],'original_labels':phase['split_label_review'],
        'original_mechanics':phase['expansion_review'],'earlier_target_retention_sensitivity':phase['target_retention_sensitivity'],
        'calibration_protocol':source['calibration_protocol'],'cases':cases,'tied_development_controls':controls,
        'original_score_world_pairs':1024,'native_replay_interpretation':'The two arms start from the same native root, hidden world and reset seed. Their actions can consume RNG differently after separation. Original factual episode, seeded continuations, and any separate later intervention are distinct.'})
    print(ref(dest),got,flush=True)


if __name__=='__main__':
    exercise()
