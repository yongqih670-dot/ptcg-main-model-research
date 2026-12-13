"""Normalize actual native rows without losing failures or changing seat strata."""

def normalize(rows, schedule, require_complete=True):
    expected={};sid=0
    for cell in schedule['cells']:
        assert cell['series_count']>0 and cell['series_count']%2==0
        for _ in range(cell['series_count']):
            expected[sid]=cell;sid+=1
    assert len({r['series_id'] for r in rows})==len(rows)
    if require_complete:assert {r['series_id'] for r in rows}==set(expected)
    result=[]
    for row in rows:
        cell=expected[row['series_id']]
        assert row['cell_id']==cell['cell_id']
        assert row['candidate_id']==cell['candidate_id'] and row['opponent_id']==cell['opponent_id']
        assert row['candidate_seat']==row['series_id']%2
        assert row['frozen_model_sha256']==schedule['policies'][row['candidate_id']]['model_sha256']
        assert row['result'] in ['win','loss','draw','error']
        score=1. if row['result']=='win' else .5 if row['result']=='draw' else 0.
        result.append({**row,'learner_seat':row['candidate_seat'],'score':score,
            'invalid_actions':row['policy_invalid_count'],
            'random_fallbacks':row.get('internal_random_fallback_count',0),
            'timeouts':int('TIMEOUT' in row['statuses'])})
    return sorted(result,key=lambda r:r['series_id'])
