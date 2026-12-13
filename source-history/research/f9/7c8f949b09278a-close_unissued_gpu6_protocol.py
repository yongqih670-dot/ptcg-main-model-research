"""Close the superseded, entirely unissued GPU6 measurement protocol."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,check_sources,registrations,PROJECT
from accounting import availability

def main():
    assert not registrations() and not (PROJECT/'research/autonomy/job.lock').exists()
    check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
    stop=read(ROOT/'reports/GPU_PORTABILITY_PREMEASUREMENT_STOP_CONFIRMED.json')
    assert stop['exact_process_exited'] and stop['new_B_registrations']==0
    for name,script in [('metadata','seal_archive_metadata.py'),('originals','finalize_archives.py')]:
        if availability(planning_api_version=4)['CPU']*3600<1900:
            raise RuntimeError('Protect full CPU closure and final reserves')
        started=time.monotonic()
        try:
            with (ROOT/'reports'/('gpu6-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('gpu6-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
                completed=subprocess.run([sys.executable,'-B',str(ROOT/script)],stdout=out,stderr=err,timeout=1850)
        finally:
            save_new(ROOT/'reports'/('preparation-unissued-gpu6-close-'+name+'.json'),{'aggregation_id':'framework-v5-unissued-gpu6-close-'+name,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual bounded read-only archival closure after user-authorized GPU portability; originals retained.','science_credit':0})
        if completed.returncode:raise RuntimeError('Original closure failed: '+name)
        print(json.dumps({'closed_stage':name}),flush=True)
    archive=read(ROOT/'reports/FINAL_ARCHIVE.json')
    assert archive['complete'] and archive['server_case_census_exactly_covered'] and archive['all_original_bytes_retained_both_sides']
    save_new(ROOT/'reports/preparation-unissued-gpu6-final-audit.json',{'aggregation_id':'framework-v5-unissued-gpu6-final-audit','kind':'CPU','charged_seconds':60,'method':'Conservative60second bounded allowance for exact fee seal, source/registration audit and supersession receipt; includes this wrapper CPU, no extra work after sealing.','science_credit':0})
    began=time.monotonic()
    from accounting import snapshot
    costs=snapshot(True)
    check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
    assert not registrations() and not (PROJECT/'research/autonomy/job.lock').exists()
    row={'status':'SUPERSEDED_BEFORE_ANY_B_MEASUREMENT_FOR_DIRECT_USER_GPU_PORTABILITY','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'direct_user_text':'能否换张卡进行验收','original_four_B_authority_unchanged':True,'new_B_registrations':0,'new_GPU_jobs':0,'scientific_training':False,'old_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'old_source_bytes_unchanged':True,'full_original_archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'originals_complete_both_sides':True,'final_cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'this_revision_hours':costs['this_revision_hours'],'cumulative_pending_hours':costs['cumulative_unaggregated_prior_and_v5_hours'],'ordinary_hours_remaining':costs['ordinary_hours_remaining'],'parent_V4_invalid_unchanged':True,'no_new_Goal_chat_agent_heartbeat':True,'no_production_activation':True,'next':'New prospective revision may bind ONE initially idle authorized GPU4-7 before its protocol freezes; all four new B cases must retain that exact index/UUID. No measurement was retried or replaced.','final_audit_actual_seconds':time.monotonic()-began}
    assert row['final_audit_actual_seconds']<60
    save_new(ROOT/'reports/UNISSUED_PROTOCOL_SUPERSESSION.json',row)
    (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(row),flush=True)
if __name__=='__main__':main()
