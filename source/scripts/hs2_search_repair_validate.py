"""Validate the narrow metadata repair on all real original402 results."""
from pathlib import Path
import copy,json,shutil,sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab import evaluate
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'
FOLDER=BASE/'search-recovery-20261118'

def main():
    source=BASE/'search/native-S1';original=(source/'series.jsonl').read_bytes();rows=[json.loads(x) for x in original.splitlines()];assert len(rows)==402
    s=read_json(ROOT/'research/autonomy/state.json');h=s['forward_phases']['HS2'];schedule=read_json(ROOT/h['search_schedule']['path']);tasks={t['series_id']:t for t in schedule['tasks']['S1']}
    extras={'candidate_id','opponent_id','runtime_platform','hypothetical_branches_PPO_credit'}
    for row in rows:
        raw=read_json(source/'results'/f"{row['series_id']:05}.json")
        assert set(row)-set(raw)==extras and {k:row[k] for k in raw}==raw
        assert row['candidate_id']=='S1' and row['opponent_id']==tasks[row['series_id']]['opponent_id'] and row['runtime_platform']=='linux' and row['hypothetical_branches_PPO_credit']==0
    attempt=1
    while (FOLDER/f'cpu-fixture-{attempt:03}').exists():attempt+=1
    fixture=FOLDER/f'cpu-fixture-{attempt:03}'
    scratch=fixture/'HS2-scale-prediction-20261116/search/native-S1';scratch.mkdir(parents=True);shutil.copytree(source/'results',scratch/'results');(scratch/'series.jsonl').write_bytes(original)
    recovered=evaluate.recover_rows(scratch);assert recovered==rows and (scratch/'series.jsonl').read_bytes()==original
    path=scratch/'results/00000.json';raw=path.read_bytes();value=json.loads(raw);value['result']='win' if value['result']!='win' else 'loss';atomic_json(path,value)
    try:evaluate.recover_rows(scratch)
    except ValueError:pass
    else:raise AssertionError('Changed game result was accepted')
    path.write_bytes(raw);value=json.loads(raw);value['hypothetical_branches_PPO_credit']=1;atomic_json(path,value)
    try:evaluate.recover_rows(scratch)
    except ValueError:pass
    else:raise AssertionError('Incorrect metadata was accepted')
    path.write_bytes(raw)
    (scratch/'series.jsonl').write_bytes(b'\n'.join(original.splitlines()[:-1])+b'\n')
    with patch.object(evaluate.sys,'platform','linux'):assert evaluate.recover_rows(scratch)==rows
    assert [json.loads(x) for x in (scratch/'series.jsonl').read_bytes().splitlines()]==rows
    other=fixture/'unrelated';other.mkdir();(other/'results').mkdir();(other/'series.jsonl').write_bytes(original.splitlines()[0]+b'\n');(other/'results/00000.json').write_bytes(raw)
    try:evaluate.recover_rows(other)
    except ValueError:pass
    else:raise AssertionError('Unrelated experiment equality was relaxed')
    assert (source/'series.jsonl').read_bytes()==original
    proof={'at':utcnow(),'accepted':True,'original_S1_complete_BO3':402,'original_series_sha256':sha256(source/'series.jsonl'),'all_original_game_fields_exact':True,'only_four_identity_fields_differ':sorted(extras),'actual402_recovery_exact':True,'no_duplicate_or_repeated_BO3':True,'changed_game_result_rejected':True,'wrong_metadata_rejected':True,'unrelated_scope_unchanged':True,'last_uncommitted_complete_result_recovered_without_replay':True,'new_inference_optimizer_or_game_steps':0,'before_evaluate_sha256':sha256(FOLDER/'before/evaluate.py'),'fixed_evaluate_sha256':sha256(ROOT/'ptcg_lab/evaluate.py')}
    atomic_json(FOLDER/'CPU_RECOVERY_ACCEPTED.json',proof);print(json.dumps(proof),flush=True)

if __name__=='__main__':main()
