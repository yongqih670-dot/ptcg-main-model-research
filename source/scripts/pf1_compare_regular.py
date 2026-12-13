"""Compare the four archived representative PF1 trials in frozen ABBA order."""
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_parallel_service import representative_limits
from scripts.pf1_e2e_pilot import need, verify_regular_return


ORDER = ('baseline', 'candidate', 'candidate', 'baseline')


def summarize(cases):
    need(tuple(row['variant'] for row in cases) == ORDER, 'Frozen case order is incomplete or differs')
    need(len({row['invocation_id'] for row in cases}) == 4, 'A service invocation was reused')
    need(len({row['clock_domain'] for row in cases}) == 1, 'Cases do not share the local monotonic clock domain')
    need(all(a['archive_verified_ns'] < b['launch_ns'] for a, b in zip(cases, cases[1:])),
         'Next case started before previous complete archive verification')
    comparisons = []
    for base, candidate in ((cases[0], cases[1]), (cases[3], cases[2])):
        comparisons.append({'baseline_ordinal': base['ordinal'],'candidate_ordinal': candidate['ordinal'],
                            'end_to_end_gain_fraction': 1-candidate['end_to_end_seconds']/base['end_to_end_seconds'],
                            'per_effective_decision_gain_fraction': 1-candidate['end_to_end_per_effective']/base['end_to_end_per_effective'],
                            'per_complete_BO3_gain_fraction': 1-candidate['end_to_end_per_BO3']/base['end_to_end_per_BO3']})
    both = all(row['end_to_end_gain_fraction'] > 0 and row['per_effective_decision_gain_fraction'] > 0 for row in comparisons)
    return {'cases': cases, 'order_block_comparisons': comparisons,
            'median_end_to_end_gain_fraction': statistics.median(row['end_to_end_gain_fraction'] for row in comparisons),
            'median_per_effective_decision_gain_fraction': statistics.median(row['per_effective_decision_gain_fraction'] for row in comparisons),
            'both_blocks_faster_in_wall_and_per_effective_decision': both,
            'native_RNG_paired': False, 'statistical_significance_claimed': False,
            'total_GPU_device_seconds': sum(row['GPU_device_seconds'] for row in cases),
            'total_measured_CPU_seconds': sum(row['total_measured_CPU_seconds'] for row in cases),
            'formal_enablement': False}


def verify_case(directory, ordinal, variant, plan, plan_sha, *, verified_result=None):
    originals = directory/'originals'
    timing = read_json(directory/'CASE_TIMING.json')
    terminal = read_json(originals/'terminal-return.json')
    identity = terminal['identity']
    need(timing['ordinal'] == ordinal and timing['variant'] == variant and timing['plan_sha256'] == plan_sha
         and timing['service_identity'] == identity and timing['terminal_sha256'] == sha256(originals/'terminal-return.json')
         and timing['metrics_sha256'] == sha256(originals/'metrics.json'), 'Case timing evidence has a different frozen identity')
    parameters = read_json(originals/'parameters.json')
    expected = plan['profiles'][variant]['parameters']
    need(all(parameters[key] == value for key, value in expected.items())
         and parameters['engineering_only'] is True and parameters['CPU_cores'] == 2
         and len(parameters['parallel_gpus']) == 1, 'Archive parameters differ from the frozen comparison')
    maximum = representative_limits(parameters)['GPU_seconds_per_case']
    result = verified_result if verified_result is not None else verify_regular_return(originals, identity, maximum_service_seconds=maximum)
    began, returned = timing['launch_ns'], timing['archive_verified_ns']
    end_to_end = (returned-began) / 1e9
    need(type(began) is int and type(returned) is int and end_to_end >= result['GPU_device_seconds']
         and isinstance(timing['clock_domain'], str) and timing['clock_domain'], 'Incomplete launch-to-archive monotonic clock')
    support_cpu = [timing['server_archive_CPU_seconds'], timing['controller_CPU_seconds'], timing['server_wait_CPU_seconds']]
    need(all(type(x) in (int,float) and math.isfinite(x) and x >= 0 for x in support_cpu), 'Invalid archive or controller CPU accounting')
    return {**result,'ordinal':ordinal,'variant':variant,'clock_domain':timing['clock_domain'],
            'invocation_id':identity['invocation_id'],'launch_ns':began,'archive_verified_ns':returned,
            'device':parameters['parallel_gpus'][0], 'archive_protocol':timing['archive_protocol'],
            'end_to_end_seconds':end_to_end,'end_to_end_per_effective':end_to_end/result['unique_first_epoch_decisions'],
            'end_to_end_per_BO3':end_to_end/result['complete_BO3'],
            'server_archive_CPU_seconds':support_cpu[0], 'controller_CPU_seconds':support_cpu[1],
            'server_wait_CPU_seconds':support_cpu[2],
            'total_measured_CPU_seconds':result['CPU_process_and_child_seconds']+sum(support_cpu),
            'case_timing_sha256':sha256(directory/'CASE_TIMING.json')}


def main(plan_path, output, directories):
    need(len(directories) == 4 and not output.exists(), 'Need four complete cases and a new report path')
    plan = read_json(plan_path)
    need(tuple(plan['cases']) == ORDER and plan['only_changed_factor'] == 'logical_byte_census', 'Unexpected comparison plan')
    plan_sha = sha256(plan_path)
    cases = [verify_case(path, ordinal, variant, plan, plan_sha)
             for ordinal, (variant,path) in enumerate(zip(ORDER,directories),1)]
    need(all(row['device'] == cases[0]['device'] and row['archive_protocol'] == cases[0]['archive_protocol'] for row in cases),
         'Card or archive protocol changed across the comparison')
    atomic_json(output, {'at':utcnow(), 'frozen_plan_sha256':plan_sha, **summarize(cases)})
    print(json.dumps({'report': str(output), 'four_cases_verified': True}))


if __name__ == '__main__':
    plan_path, output, *directories = map(Path, sys.argv[1:])
    main(plan_path, output, directories)
