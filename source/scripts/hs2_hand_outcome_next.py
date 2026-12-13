"""Execute the frozen matched models and main independent forecast comparison."""
from pathlib import Path
import gzip
import hashlib
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_control import launch, publish
from scripts.hs2_hand_outcome_data import STAGE, STUDY
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study


def single(reference):
    group=read_json(verify(reference))
    item,=group['lanes']
    return read_json(verify(item))


def uncompressed_sha(path):
    digest=hashlib.sha256()
    with gzip.open(verify(path),'rb') as file:
        for chunk in iter(lambda:file.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def prediction():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        if phase['status'] in ('features_complete','fit_failed'):
            artifacts=read_json(verify(phase['protocol']))['feature_runtime']
            fixture_path='ptcg_lab/hs2_hand_outcome.py'
            if phase['status']=='fit_failed' and not phase.get('fixture_correction'):
                previous=phase['runs'][-1]
                error=ROOT/'runs'/previous['run_id']/'lane-00/stderr.log'
                if 'No-hand invariance or true-hand distinction failed' not in error.read_text(encoding='utf-8'):
                    raise ValueError('The exact zero-update fixture failure is required for this receipt')
                before=ref(STUDY/'FIXTURE_ORIGINAL.py')
                old=next(r for r in artifacts if r['path']==fixture_path)
                if before['sha256']!=old['sha256']:
                    raise ValueError('Engineering correction must preserve exact previous source bytes')
                path=STUDY/'MASK_FIXTURE_CORRECTION.json'
                atomic_json(path,{'at':utcnow(),'original':before,'updated':ref(ROOT/fixture_path),
                    'reason':'Float32 GEMM used slightly different arithmetic in different batch rows. Test replacement at the identical batch position. Masked inputs and logits are now required bitwise equal across repeat calls.',
                    'failed_zero_update_attempt':previous['attempt'],'error':ref(error),
                    'registered_model_forward_or_training_change':False})
                phase['fixture_correction']=ref(path)
                state['budget_used']['new_workspace_artifacts_gib']+=(path.stat().st_size+verify(before).stat().st_size)/GIB
                publish(state,phase,'fit_failed','Retry the same matched training after the exact zero-update fixture fix')
            for item in artifacts:
                if item['path']==fixture_path and phase.get('fixture_correction'):
                    repair=read_json(verify(phase['fixture_correction']))
                    verify(repair['updated'])
                else:
                    verify(item)
            extras={'features':phase['features'],'metrics_runtime':[ref(ROOT/name) for name in (
                'scripts/hs2_hand_outcome_fit.py','scripts/hs2_hand_outcome_report.py',
                'scripts/hs2_hand_outcome_blind_inputs.py')]}
            launch(state,phase,'fit',[{'matched_fit':True}],'scripts/hs2_hand_outcome_fit.py',3600,extras,width=1)
        if phase['status'] in ('fit_complete','blind_failed'):
            fit=single(phase['fit'])
            binding=read_json(verify(fit['blind_binding']))
            assert binding['endpoint_ref']==fit['endpoints'] and binding['unblinded_sources']==0
            for item in binding['metrics_runtime']:
                verify(item)
            phase.update(endpoints=fit['endpoints'],blind_binding=fit['blind_binding'])
            publish(state,phase,'blind_ready','Open only the prospectively frozen matched evaluation roster')
            print(fit,flush=True)
            launch(state,phase,'blind',binding['assignments'],'scripts/hs2_hand_outcome_blind_inputs.py',5400)
        if phase['status'] in ('blind_complete','prediction_readout_failed'):
            binding=read_json(verify(phase['blind_binding']))
            report_path='scripts/hs2_hand_outcome_report.py'
            if phase['status']=='prediction_readout_failed' and not phase.get('readout_correction'):
                failure=phase['runs'][-1]
                run=ROOT/'runs'/failure['run_id']/'lane-00'
                error=run/'stderr.log'
                if 'numpy boolean subtract' not in error.read_text(encoding='utf-8') or (run/'PREDICTION_READOUT.json').exists():
                    raise ValueError('The expected zero-output accuracy dtype failure is required')
                before=ref(STUDY/'READOUT_ORIGINAL.py')
                expected=next(x for x in binding['metrics_runtime'] if x['path']==report_path)
                if before['sha256']!=expected['sha256']:
                    raise ValueError('Cannot verify the originally bound readout')
                path=STUDY/'ACCURACY_DTYPE_CORRECTION.json'
                atomic_json(path,{'at':utcnow(),'original':before,'replacement':ref(ROOT/report_path),'failure':ref(error),
                    'unchanged_blind_cache':phase['blind'],'failed_attempt':failure['attempt'],
                    'reason':'Convert boolean correctness to float before subtraction. No prediction, Brier, log loss, endpoint or roster change.'})
                phase['readout_correction']=ref(path)
                state['budget_used']['new_workspace_artifacts_gib']+=(path.stat().st_size+verify(before).stat().st_size)/GIB
                publish(state,phase,'prediction_readout_failed','Reuse the frozen main cache after the accuracy dtype correction')
            if phase['status']=='prediction_readout_failed' and phase.get('readout_correction') and not phase.get('readout_json_correction'):
                last=phase['runs'][-1]
                output=ROOT/'runs'/last['run_id']/'lane-00'
                error=output/'stderr.log'
                if 'Object of type float32 is not JSON serializable' in error.read_text(encoding='utf-8'):
                    prior=read_json(verify(phase['readout_correction']))
                    before=ref(STUDY/'READOUT_DTYPE_FIRST_CORRECTION.py')
                    if before['sha256']!=prior['replacement']['sha256']:
                        raise ValueError('Cannot verify the unmodified predecessor of the JSON dtype repair')
                    raw=ref(output/'PAIRED_WDL_FRAMES.json.gz')
                    path=STUDY/'READOUT_JSON_DTYPE_CORRECTION.json'
                    atomic_json(path,{'at':utcnow(),'original':before,'replacement':ref(ROOT/report_path),
                        'already_scored_raw':raw,'unchanged_raw_uncompressed_sha':uncompressed_sha(raw),
                        'failure':ref(error),'failed_attempt':last['attempt'],
                        'reason':'Serialize NumPy floating scalar readouts as native floats. All paired raw probabilities and source rows must reproduce byte-for-byte before publication.'})
                    phase['readout_json_correction']=ref(path)
                    state['budget_used']['new_workspace_artifacts_gib']+=(path.stat().st_size+verify(before).stat().st_size)/GIB
                    publish(state,phase,'prediction_readout_failed','Reproduce the exact paired predictions and finalize JSON')
            for item in binding['metrics_runtime']:
                if item['path']==report_path and phase.get('readout_correction'):
                    repair=phase.get('readout_json_correction') or phase['readout_correction']
                    verify(read_json(verify(repair))['replacement'])
                else:
                    verify(item)
            extras={name:phase[name] for name in ('blind_binding','blind')}
            result=launch(state,phase,'prediction_readout',[{'only_opening':True}],
                          'scripts/hs2_hand_outcome_report.py',1200,extras,width=1)
            report=single(result)['prediction_report']
            if 'readout_json_correction' in phase:
                recovery=read_json(verify(phase['readout_json_correction']))
                ready=read_json(verify(report))['raw_paired_frames']
                if uncompressed_sha(ready)!=recovery['unchanged_raw_uncompressed_sha']:
                    raise ValueError('Prediction probabilities or frame IDs changed in the dtype retry')
            phase['prediction_report']=report
            publish(state,phase,'prediction_complete','Execute the action-ranking study irrespective of the WDL result')
            print(phase['prediction_report'],flush=True)


if __name__=='__main__':
    prediction()
