"""An explicit versioned merge; original error rows remain in their old archive."""
import hashlib,json
from scripts.pb2_final_scores import normalize


def merge(original,correction_rows,schedule,slots):
    expected={v['series_id']:v for v in slots};before={v['series_id']:v for v in original}
    assert len(before)==len(original)==sum(c['series_count'] for c in schedule['cells'])
    assert set(expected)=={sid for sid,row in before.items() if row['result']=='error'}
    corrected=normalize(correction_rows,schedule,require_complete=False);after={v['series_id']:v for v in corrected}
    assert len(after)==len(corrected) and set(after)==set(expected)
    provenance=[]
    for sid,row in after.items():
        old=before[sid];slot=expected[sid]
        assert old['candidate_id'] in ['parent','BC'] and old['result']=='error'
        assert all(row[key]==old[key]==slot[key] for key in ['series_id','candidate_id','opponent_id','cell_id','candidate_seat'])
        assert row['frozen_model_sha256']==old['frozen_model_sha256']
        digest=lambda value:hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        provenance.append({'series_id':sid,'original_error_row':slot['original_error_row'],
            'original_normalized_row_sha256':digest(old),'corrected_normalized_row_sha256':digest(row),'new_result':row['result']})
    merged=[after.get(row['series_id'],row) for row in original]
    assert all(new==old for new,old in zip(merged,original) if old['series_id'] not in expected)
    return merged,provenance
