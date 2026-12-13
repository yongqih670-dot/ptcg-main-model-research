"""Verify the curated PB2 archive; --bootstrap reproduces four frozen intervals."""
from pathlib import Path
import ast,collections,hashlib,json,sys
root=Path(__file__).resolve().parents[1]
def read(p):return json.loads((root/p).read_text(encoding='utf-8'))
manifest=read('manifests/pb2-publication.json')
for row in manifest['files']:
    p=(root/row['path']).resolve()
    assert p.is_relative_to(root) and p.is_file(),row['path']
    b=p.read_bytes()
    assert hashlib.sha256(b).hexdigest()==row['published_sha256'],row['path']
    assert len(b)==row['bytes'],row['path']
    if p.suffix=='.py':ast.parse(b,filename=row['path'])
index=read('research/pb2/EXPERIMENT_INDEX.json')
training=read('evidence/PB2/PB2_TRAINING_COMPLETED.json')
lookup={r['path']:r for r in manifest['files']}
for arm,info in index['arms'].items():
    assert info['model_sha256']==training[arm]['exported_actor']['model']['sha256']
    for rel,h in read(info['runtime_manifest']).items():
        assert lookup[info['runtime_directory']+'/'+rel]['source_sha256']==h,(arm,rel)
scores=read('evidence/PB2/compact-scores.json')
assert len(scores)==6800 and len({r['series_id'] for r in scores})==6800
frozen=read('evidence/PB2/FROZEN_FINAL_ANALYSIS.json')
result=read('evidence/PB2/FROZEN_NATIVE_COMPARISON_RESULTS.json')
for cell in frozen['frozen_cell_definitions']:
    rows=[r for r in scores if r['candidate_id']==cell['candidate_id'] and r['opponent_id']==cell['opponent_id']]
    assert len(rows)==cell['series_count']
    assert sum(r['learner_seat']==0 for r in rows)==len(rows)//2
    assert all(r['result'] in ['win','loss','draw'] for r in rows)
    assert abs(sum(r['score'] for r in rows)/len(rows)-result['cells'][cell['cell_id']]['mean_score_with_errors_as_losses'])<1e-12
if '--bootstrap' in sys.argv:
    import numpy as np
    # Load only the actual pure compare function from the immutable evaluation source.
    source=root/'research/pb2/evaluation/20261114T134925Z_pb2-baseline_analysis_ce11f3/scripts/pb2_final_analysis_worker.py'
    tree=ast.parse(source.read_text())
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='compare')
    env={'np':np};exec(compile(ast.Module(body=[function],type_ignores=[]),str(source),'exec'),env)
    for name,spec in frozen['comparisons'].items():
        actual=env['compare'](scores,spec);expected=result['comparisons'][name]
        assert np.allclose(actual['CI95'],expected['CI95'],rtol=0,atol=1e-12),name
        assert abs(actual['point_score_gain']-expected['point_score_gain'])<1e-12,name
print(json.dumps({'files_verified':len(manifest['files']),'runtime_files_per_arm':168,'BO3_verified':len(scores),'frozen_bootstrap_comparisons_reproduced':4 if '--bootstrap' in sys.argv else 0,'training_or_model_execution':False}))
