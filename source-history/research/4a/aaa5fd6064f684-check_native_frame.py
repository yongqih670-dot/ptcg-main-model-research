"""Adversarial CPU checks; explicitly not real-CUDA telemetry acceptance."""
import copy,json,pathlib,time
from native_frame import interpret,Unobserved,GPU_UUID
ROOT=pathlib.Path(__file__).resolve().parent
UNIT='ptcg-framework-v8-test.service';ALLOWED={'3218655':{'uid':1005,'start_ticks':93994767}}

def base():
    def resident(pid,ticks,group):
        return {'pid':pid,'GPU_uuid':GPU_UUID,'framebuffer_MiB':1980 if pid==3218655 else 504,
                'identity':{'uid':1005,'start_ticks':ticks,'cgroup':'0::/system.slice/'+group}}
    rows=[resident(3218655,93994767,'cron.service'),resident(17,123,UNIT)]
    return {'GPU_uuid':GPU_UUID,'size_returncode':7,'read_returncode':0,'returned_count':1,
            'last_seen_us':100000000,'call_started_unix':101.0,'call_ended_unix':101.05,
            'inventory_before':rows,'inventory_after':copy.deepcopy(rows),
            'records':[{'pid':17,'timestamp_us':100900000,'SM':10,'memory':2,'encoder':0,'decoder':0}]}

def main():
    tests=[]
    def reject(name,change):
        evidence=base();change(evidence)
        try:interpret(evidence,3218655,100.,101.,UNIT,ALLOWED)
        except (ValueError,Unobserved):tests.append(name);return
        raise AssertionError('Unsafe evidence accepted: '+name)
    idle=interpret(base(),3218655,100.,101.,UNIT,ALLOWED)
    assert idle['SM']==idle['memory']==0 and idle['kind'].startswith('ZERO_DERIVED') and not idle['samples'];tests.append('complete_active_frame_certifies_documented_idle_omission')
    evidence=base();evidence['records'].append({'pid':3218655,'timestamp_us':100900000,'SM':14,'memory':6,'encoder':0,'decoder':0});evidence['returned_count']=2
    numeric=interpret(evidence,3218655,100.,101.,UNIT,ALLOWED)
    assert numeric['SM']==14 and numeric['memory']==6 and numeric['kind']=='EXPLICIT_NUMERIC_NATIVE_RECORDS';tests.append('observed_foreign_values_preserved')
    reject('not_found_never_zero',lambda e:e.update(read_returncode=6))
    reject('unsupported_never_zero',lambda e:e.update(read_returncode=3))
    reject('truncated_buffer',lambda e:e.update(returned_count=2))
    reject('empty_success_table',lambda e:e.update(records=[],returned_count=0))
    reject('stale_record',lambda e:e['records'][0].update(timestamp_us=99999999))
    reject('future_record',lambda e:e['records'][0].update(timestamp_us=101100000))
    reject('wrong_gpu',lambda e:e.update(GPU_uuid='wrong'))
    reject('inactive_owned_sample',lambda e:e['records'][0].update(SM=0,memory=0))
    reject('unidentified_process',lambda e:e['records'][0].update(pid=99))
    reject('corrupt_utilization',lambda e:e['records'][0].update(SM=101))
    reject('boolean_not_numeric_utilization',lambda e:e['records'][0].update(SM=True))
    reject('reused_foreign_PID',lambda e:e['inventory_after'][0]['identity'].update(start_ticks=93994768))
    reject('foreign_UID_changed',lambda e:e['inventory_after'][0]['identity'].update(uid=1006))
    reject('foreign_disappeared',lambda e:e['inventory_after'].pop(0))
    reject('owned_cgroup_substring_not_ownership',lambda e:e['inventory_before'][1]['identity'].update(cgroup='0::/system.slice/x'+UNIT))
    reject('cursor_not_bound',lambda e:e.update(last_seen_us=0))
    reject('late_acquisition',lambda e:e.update(call_ended_unix=103.))
    def duplicate(e):e['records'].append(copy.deepcopy(e['records'][0]));e['returned_count']=2
    reject('duplicate_sample',duplicate)
    def disjoint(e):
        row=copy.deepcopy(e['inventory_before'][1]);row['pid']=18;row['identity']['start_ticks']=124;e['inventory_before'].append(row);e['inventory_after'].append(copy.deepcopy(row))
        record=copy.deepcopy(e['records'][0]);record.update(pid=18,timestamp_us=100800000);e['records'].append(record);e['returned_count']=2
    reject('different_native_frame_timestamps',disjoint)
    row={'status':'PASS','CPU_adversarial_checks':len(tests),'checks':tests,'actual_GPU_co_load_acceptance':False,
         'scientific_training_authorized':False,'new_benchmark_authorized':False,'idle_omission_criterion_is_prospective_only':True,
         'at_unix':time.time()}
    (ROOT/'CPU_NATIVE_FRAME_CHECKS.json').write_text(json.dumps(row,indent=2));print(json.dumps(row))
if __name__=='__main__':main()
