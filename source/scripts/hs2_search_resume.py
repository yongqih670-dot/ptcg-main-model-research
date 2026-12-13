"""Continue frozen S1/S2 slots from actual complete original journals."""
from pathlib import Path
import json,math,os,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.hs2_prediction_sequence import state,save,ref,amend,run_script
from scripts.ptcg_ssh_transfer import return_reserve_seconds
BASE=ROOT/'research/autonomy/activations/HS2-scale-prediction-20261116'

def rows_at(path):
    if not path.exists():return []
    raw=path.read_bytes();assert not raw or raw.endswith(b'\n');rows=[json.loads(x) for x in raw.splitlines()]
    assert len(rows)==len({r['series_id'] for r in rows});return rows

def source_run(h,arm,n):
    for rid in reversed(h['evaluation_run_ids']):
        run=ROOT/'runs'/rid;path=run/'metrics.json'
        if not path.exists():continue
        m=read_json(path)
        if m.get('candidate_id')==arm and m.get('series_returned')==n and read_json(run/'attempts.json')[0]['result']=='completed':return rid
    raise ValueError('No successfully archived original prefix source')

def main():
    program=Path(sys.argv[1]).resolve();folder=program.parent;config=read_json(program);end=config['deadline_unix']
    for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/config['repair']['path'])['accepted']
    s,h=state();assert not s['active_run_id'] and not s['active_job'] and not h['finite_prediction_sequence'] and not (ROOT/'research/autonomy/job.lock').exists()
    assert h['search_schedule']==config['search_schedule'] and h['search_template']==config['search_template'] and h['search_actual_acceptance']==config['search_acceptance']
    for binding in (h['search_schedule'],h['search_template'],h['search_actual_acceptance'],config['original_402_series']):assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/h['search_actual_acceptance']['path'])['accepted'] and not h['PPO_training_admitted']
    identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),'deadline_unix':end,'controller_thread_id':s['controller_thread_id']}
    h['finite_prediction_sequence']=identity;h['managed_finite_terminal']={'PID':os.getpid(),'PTY':True,'no_new_Goal_chat_agent_or_heartbeat':True};save(s);atomic_json(folder/'process.json',identity);index=0
    forecast=config['measured_BO3_seconds'];completed=False
    try:
        for arm in ('S1','S2'):
            if arm in h['search_completed']:continue
            out=BASE/'search'/('native-'+arm)
            for segment in range(8):
                s,h=state();rows=rows_at(out/'series.jsonl');done=len(rows);assert done<410
                plan=read_json(ROOT/h['search_schedule']['path']);tasks={t['series_id']:t for t in plan['tasks'][arm]}
                assert all(r['candidate_id']==arm and r['opponent_id']==tasks[r['series_id']]['opponent_id'] and r['candidate_seat']==r['series_id']%2 for r in rows)
                if rows:forecast=max(forecast,sum(r['seconds'] for r in rows)/done)
                reserve=return_reserve_seconds(410,config['archive_bytes_per_BO3_conservative'],config['measured_return_bytes_per_second'])
                remaining=410-done;needed=remaining*forecast+reserve+180;ticket=min(21600,max(3600,math.ceil(needed*1.3/300)*300))
                other=410*forecast+reserve+180 if arm=='S1' else 0
                raws=math.ceil(needed/(21600-reserve))+(math.ceil(other/(21600-reserve)) if other else 0)
                h['raw_limits']['evaluation']=max(h['raw_limits']['evaluation'],len(h['evaluation_run_ids'])+raws);save(s)
                amend(folder,'cpu',needed+other,raws,ticket,config['repair']);s,h=state()
                cfg={'ticket_seconds':ticket,'return_reserve_seconds':reserve,'output_folder':out.relative_to(ROOT).as_posix(),'expected_growth_bytes':2107575327,'schedule':h['search_schedule'],'candidate_id':arm}
                if rows:cfg['previous_run']=source_run(h,arm,done)
                if arm=='S2':cfg['analysis_inputs']={a:h['search_completed'][a]['series'] for a in ('S0','S1')}
                h['evaluation_job_configurations']['search_native']=cfg;h.update(status='search_evaluation',active_stage='native_'+arm,next_action='Finish remaining original fixed410 slots S1 thenS2; no model, prior, budget-rule, opponent, seed or threshold changes; no PPO')
                s['current_phase']='HS2_SEARCH_'+arm;save(s);index+=1
                run_script(folder,index,'scripts/hs2_evaluation_job.py',['search_native'],ticket,end)
                s,h=state();rid=h['last_evaluation_run_id'];m=read_json(ROOT/'runs'/rid/'metrics.json');assert m['candidate_id']==arm and m['series_returned']>done
                assert all(m['summary'][k]==0 for k in ('errors','invalid_actions','internal_random_fallbacks','timeouts'))
                if arm=='S1':
                    original=ROOT/config['original_402_series']['path'];archive_source=ROOT/'runs'/config['original_successful_source_run_id']/'artifacts.zip'
                    import zipfile
                    with zipfile.ZipFile(archive_source) as z:prefix=z.read(original.relative_to(ROOT).as_posix())
                    assert original.read_bytes().startswith(prefix)
                if m['complete']:
                    assert m['series_returned']==410;h['search_completed'][arm]={'run_id':rid,'metrics':ref(out/'metrics.json'),'series':ref(out/'series.jsonl')};save(s);break
            else:raise RuntimeError('Original frozen arm still incomplete after eight bounded segments; original prefixes retained')
        result=read_json(BASE/'search/native-S2/SEARCH_COMPARISON_RESULTS.json');assert result['complete'] and result['actual_BO3']==1230
        s,h=state();h['search_result']=ref(BASE/'search/native-S2/SEARCH_COMPARISON_RESULTS.json');h.update(status='search_promising' if result['search_promising_gate_passed'] else 'search_not_supported',active_stage='search_stage_complete',next_action='Freeze originally conditional T0/T1 each+163840 only after original search gates passed' if result['search_promising_gate_passed'] else 'Report all original fixed S0/S1/S2 results; conditional search/PPO route stops for lack of support',PPO_training_admitted=False)
        s['current_phase']='HS2_SEARCH_COMPLETE';save(s);completed=True;atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'result':h['search_result'],'PPO_credit':0,'original_failures_and_all_fees_retained':True})
    except BaseException as exc:
        atomic_json(folder/'STOPPED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1500],'all_original_complete_prefixes_and_fees_retained':True});raise
    finally:
        s,h=state();current=h.get('finite_prediction_sequence')
        if current and current['pid']==os.getpid():
            h.setdefault('closed_finite_prediction_sequences',[]).append({**identity,'closed_at':utcnow(),'result':'completed' if completed else 'stopped_with_original_progress'});h['finite_prediction_sequence']=None;save(s)

if __name__=='__main__':main()
