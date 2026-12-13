import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import time
import zipfile

import torch

from ptcg_lab.io import atomic_json, read_json, sha256
from ptcg_lab.pf1_background import SERVER_SCHEMA
from ptcg_lab.pf1_parallel_service import service_command
from ptcg_lab.pf1_regular_return import pack_regular
from scripts.pf1_compare_regular import ORDER, summarize
from scripts.pf1_e2e_pilot import verify_regular_return
from scripts.pf1_e2e_worker import FIRST_SERIES, REGULAR_UPDATE, coverage_report, workload
from scripts.pf1_run_regular_abba import run_cases


def archive_fixture(root):
    identity = {'unit': 'fixture', 'invocation_id': 'a'*32, 'boot_id': 'fixture'}
    for folder in ('rollouts-original', 'control/native-pilot-output/rollouts', 'rollout-server-receipts',
                   'prediction-checkpoints', 'prediction-server-receipts'):
        (root / folder).mkdir(parents=True)
    rows, decisions = [], []
    for sid in range(FIRST_SERIES, FIRST_SERIES + 41):
        whole_bo3 = [{'PF1_unique_identity': f'PF1-S4:{sid}:0:{i}'} for i in range(201)]
        decisions.extend(whole_bo3)
        relative = f'rollouts-original/{sid:06}.pt'
        raw = root / relative
        torch.save({'series_id': sid, 'trajectories': [{'decisions': whole_bo3}]}, raw)
        encoded = root / f'control/native-pilot-output/rollouts/{sid:06}.pt.gz'
        encoded.write_bytes(gzip.compress(raw.read_bytes()))
        row = {'series_id': sid, 'arm': 'S4', 'complete_decisions': len(whole_bo3),
               'relative_path': encoded.relative_to(root).as_posix(), 'original_source_relative_path': relative,
               'encoded_bytes': encoded.stat().st_size, 'original_bytes': raw.stat().st_size,
               'encoded_sha256': sha256(encoded), 'original_sha256': sha256(raw)}
        rows.append(row)
        atomic_json(root / 'rollout-server-receipts' / f'{sid:06}.json', {'identity': identity, 'schema': SERVER_SCHEMA,
                    'rollout_object': row, 'local_ACK_created': False})
    covered = [x['PF1_unique_identity'] for x in decisions[:400]]
    steps = [{'epoch': 0, 'decisions': 201, 'skipped_for_kl': False},
             {'epoch': 0, 'decisions': 199, 'skipped_for_kl': False},
             {'epoch': 0, 'decisions': 201, 'skipped_for_kl': True}]
    parity = {'decisions': len(decisions), 'tolerance': 1e-4}
    binding = {'scope': REGULAR_UPDATE, 'capacity_census_profile': 'legacy'}
    cold = []
    for generation in (1, 2):
        first = generation == 1
        state = {'pending': decisions if first else [], 'effective_unique': 0 if first else len(covered),
                 'partial_PPO': None, 'cursor': FIRST_SERIES + len(rows), 'version': generation,
                 'optimizer_steps': 0 if first else 2, 'rollouts_manifest': rows,
                 'updates': [] if first else [{'first_epoch_successful_unique_identities': covered,
                                                'early_KL_stop': True, 'logs': steps}]}
        raw = root / 'prediction-checkpoints' / f'{generation:06}.pt'
        torch.save({'state': state, 'binding': binding, 'generation': generation,
                    'sampling_active_partial_BO3_not_adopted': False}, raw)
        descriptor = {'generation': generation, 'binding': binding, 'checkpoint_bytes': raw.stat().st_size,
                      'checkpoint_sha256': sha256(raw)}
        package = raw.with_suffix('.zip')
        with zipfile.ZipFile(package, 'x') as archive:
            archive.write(raw, 'state.pt')
            archive.writestr('descriptor.json', json.dumps(descriptor))
        bundle = {'bytes': package.stat().st_size, 'relative_path': package.relative_to(root).as_posix(),
                  'sha256': sha256(package), 'descriptor': descriptor, 'generation': generation}
        atomic_json(root / 'prediction-server-receipts' / f'{generation:06}.json', {'identity': identity,
                    'schema': SERVER_SCHEMA, 'local_ACK_created': False, 'bundle': bundle})
        record = {'identity': identity, 'generation': generation, 'pid': generation+1, 'model_Adam_all_RNG_exact': True,
                  'state_sha256': descriptor['checkpoint_sha256'], 'full_input_parity': parity if first else None}
        atomic_json(root / f'cold-restore-{generation:06}.json', record)
        cold.append(record)
    atomic_json(root / 'terminal-return.json', {'terminal_and_empty': True, 'identity': identity,
                'properties': {'Result': 'success', 'ExecMainStatus': '0', 'ExecMainStartTimestampMonotonic': '1',
                               'ExecMainExitTimestampMonotonic': '50000001'}})
    atomic_json(root / 'metrics.json', {'scope': REGULAR_UPDATE, 'complete': True, 'science_credit': 0,
                'service_identity': identity, 'archive_rows': rows, 'completed_BO3': len(rows),
                'cold_recovery_generations': [1, 2], 'checkpoint_generations': 2, 'PPO_steps': steps, 'KL_stop': True,
                'input_parity': parity, 'capacity_census_profile': 'legacy', **coverage_report(rows, covered, 8192)})
    atomic_json(root / 'phase-timing-main.json', {'pid': 1, 'exclusive_partition_residual_seconds': 0.})
    atomic_json(root / 'REGULAR_LIFECYCLE.json', {'identity': identity, 'complete': True, 'native_pid': 1,
                'GPU_workload_has_scientific_credit': False, 'cold_restores': cold, 'CPU_process_and_child_seconds': 28.0})
    return identity


class PF1RepresentativeWorkloadTest(unittest.TestCase):
    def test_abba_requires_sequential_unreused_service_and_counts_effective_speed(self):
        cases = []
        for index, (variant, wall, valid) in enumerate(zip(ORDER, (100, 90, 88, 100), (8000, 7100, 7800, 8000))):
            launch = index*110*10**9
            cases.append({'ordinal':index+1, 'variant':variant, 'clock_domain':'fixture','invocation_id':str(index),
                          'launch_ns':launch,'archive_verified_ns':launch+wall*10**9,'end_to_end_seconds':wall,
                          'end_to_end_per_effective':wall/valid,'end_to_end_per_BO3':wall/40,
                          'GPU_device_seconds':wall/2,'total_measured_CPU_seconds':wall/4})
        report = summarize(cases)
        self.assertGreater(report['median_end_to_end_gain_fraction'], 0)
        self.assertFalse(report['both_blocks_faster_in_wall_and_per_effective_decision'])
        with self.assertRaisesRegex(RuntimeError, 'before previous complete archive'):
            summarize([cases[0], {**cases[1], 'launch_ns':0}, *cases[2:]])
        with self.assertRaisesRegex(RuntimeError, 'invocation was reused'):
            summarize([*cases[:3], {**cases[3], 'invocation_id':'0'}])

    def test_existing_job_limits_and_pilot_scope(self):
        self.assertEqual(workload({'job_seconds_max': 900, 'series_count': 6}), ('six_BO3_pilot', 6, None))
        self.assertEqual(workload({'job_seconds_max': 1800, 'workload': REGULAR_UPDATE})[-1], 8192)
        with self.assertRaisesRegex(ValueError, 'authorization'):
            workload({'job_seconds_max': 1801, 'workload': REGULAR_UPDATE})

    def test_systemd_future_bound_requires_exact_independent_authorization(self):
        digest = 'a'*64
        authority = {'schema':'PF1_representative_forward_authorization_v1','approved_by_user':True,
                     'direct_message_id':'00000000-0000-0000-0000-a23d006bb020','bounds_sha256':digest,
                     'cases':list(ORDER),'GPU_seconds_per_case':3000,'GPU_device_seconds_total':12000,
                     'CPU_only_wall_seconds_total':3900,'wall_seconds_total':15900,'server_capacity_GiB':409,
                     'formal_enablement':False}
        approved = hashlib.sha256(json.dumps(authority,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        gpu = 'GPU-00000000-0000-0000-0000-12b9377cbe7e'
        params = {'project_root':'/fixture/project','job':'/fixture/project/jobs/future_aaaaaa',
                  'parallel_gpus':[{'index':4,'uuid':gpu,'arena_mib':4096}],'gpu_uuid':gpu,
                  'CPU_cores':2,'job_seconds_max':3000,'deadline_unix':4000,'work_deadline_unix':3695,
                  'workload':REGULAR_UPDATE,'engineering_only':True,'comparison_mode':'native_e2e',
                  'representative_authorization':authority,'representative_authorization_digest':approved,
                  'representative_ordinal':1,'hs1_storage_profile':{'hard_max_bytes':409*2**30,'free_reserve_bytes':20*2**30}}
        unit, command = service_command(params,1000)
        self.assertEqual(unit,'ptcg-hybrid-prepare-cpu-aaaaaa.service')
        self.assertIn('--property=RuntimeMaxSec=2940',command)
        self.assertIn('--property=CPUQuota=200%',command)
        with self.assertRaisesRegex(ValueError,'exact approved bounds'):
            service_command({**params,'job_seconds_max':3001},1000)
        with self.assertRaisesRegex(ValueError,'independently approved'):
            service_command({**params,'representative_authorization_digest':'bad'},1000)

    def test_first_whole_bo3_crossing_is_verified(self):
        rows = [{'series_id': FIRST_SERIES+i, 'complete_decisions': n} for i, n in enumerate([7900, 300, 200])]
        self.assertEqual(coverage_report(rows[:2], ['id'], 8192)['natural_overshoot'], 8)
        with self.assertRaisesRegex(ValueError, 'first complete BO3'):
            coverage_report(rows, ['id'], 8192)

    def test_full_hash_and_cold_lifecycle_and_KL_stop(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            identity = archive_fixture(root)
            result = verify_regular_return(root, identity)
            self.assertEqual(result['complete_decisions'], 8241)
            self.assertEqual(result['unique_first_epoch_decisions'], 400)
            self.assertEqual(result['positive_PPO_steps'], 2)
            self.assertEqual(result['cold_generations'], [1, 2])
            self.assertEqual(result['GPU_device_seconds'], 50.)
            cold_path = root / 'REGULAR_LIFECYCLE.json'
            original = read_json(cold_path)
            atomic_json(cold_path, {**original, 'native_pid': original['cold_restores'][0]['pid']})
            with self.assertRaisesRegex(RuntimeError, 'lifecycle'):
                verify_regular_return(root, identity)
            atomic_json(cold_path, original)
            row = read_json(root/'metrics.json')['archive_rows'][-1]
            with (root / row['original_source_relative_path']).open('ab') as f:
                f.write(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'original does not match its receipt'):
                verify_regular_return(root, identity)

    def test_compact_return_recreates_every_raw_original(self):
        with TemporaryDirectory() as folder:
            staging = Path(folder) / 'staging'
            restored = Path(folder) / 'returned'
            identity = archive_fixture(staging)
            archive = staging / 'compact.zip'
            with self.assertRaisesRegex(ValueError, 'envelope'):
                pack_regular(staging, archive, 100)
            self.assertFalse(archive.exists())
            receipt = pack_regular(staging, archive, 136 * 2**20)
            self.assertEqual(receipt['reconstructible_original_count'], 43)
            with zipfile.ZipFile(archive) as package:
                self.assertEqual(package.namelist(), receipt['files'])
                self.assertFalse(any(name.endswith('.pt') for name in receipt['files']))
                package.extractall(restored)
            self.assertEqual(verify_regular_return(restored, identity)['complete_BO3'], 41)
            for path in staging.rglob('*.pt'):
                self.assertEqual(sha256(path), sha256(restored/path.relative_to(staging)))

    def test_finite_controller_stops_on_bad_return_and_keeps_booked_fee(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            calls = []
            identity = {'unit':'fixture','invocation_id':'test'}
            terminal = {'identity':identity,'terminal_and_empty':True,
                        'properties':{'Result':'success','ExecMainStatus':'0','ExecMainStartTimestampMonotonic':'0',
                                      'ExecMainExitTimestampMonotonic':'1000000'}}

            def connection(mode, *args):
                calls.append(mode)
                if mode == 'launch':
                    return {'identity':identity}
                if mode == 'wait':
                    return {'observation':terminal,'wait_CPU_seconds':0.1}
                return {'terminal':terminal,'archive_protocol':'invalid-format','bytes':1}

            with self.assertRaisesRegex(RuntimeError, 'Compact receipt'):
                run_cases(output,{},'plan',[{'return_archive_max_bytes':99}]*4,connection,None,
                          deadline=time.time()+15900,clock_domain='fixture')
            self.assertEqual(calls,['launch','wait','archive'])
            self.assertEqual(read_json(output/'01-baseline'/'COST.json')['GPU_device_seconds'],1.)
            self.assertFalse(read_json(output/'01-baseline'/'FAILED_STOPPED.json')['GPU_charge_pending'])
            self.assertFalse((output/'02-candidate').exists())

    def test_lost_launch_reply_never_relaunches_and_can_prove_zero_charge(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            calls = []

            def connection(mode, *args):
                calls.append(mode)
                if mode == 'launch':
                    raise TimeoutError('lost launch reply')
                return {'unit_not_found':True,'job_exists':False}

            with self.assertRaisesRegex(TimeoutError, 'lost launch reply'):
                run_cases(output,{},'plan',[{}]*4,connection,None,deadline=time.time()+15900,clock_domain='fixture')
            self.assertEqual(calls,['launch','reconcile'])
            self.assertEqual(read_json(output/'01-baseline'/'COST.json')['GPU_device_seconds'],0.)

    def test_finite_controller_waits_for_full_case_return_before_next_launch(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            calls = []
            archived = {}

            def connection(mode, case, unit, p, handle, directory, timeout, cutoff):
                calls.append((mode,directory.name))
                if mode == 'launch':
                    self.assertEqual(len(archived),sum(name=='launch' for name,_ in calls)-1)
                    return {'identity':{'unit':unit,'invocation_id':case}}
                terminal = {'identity':handle,'terminal_and_empty':True,
                            'properties':{'Result':'success','ExecMainStatus':'0','ExecMainStartTimestampMonotonic':'0',
                                          'ExecMainExitTimestampMonotonic':'1000000'}}
                if mode == 'wait':
                    return {'observation':terminal,'wait_CPU_seconds':0.1}
                return {'terminal':terminal,'archive_protocol':'PF1_regular_compact_original_bytes_v1',
                        'server_archive_CPU_seconds':0.1,'bytes':1}

            def extract(bundle, originals, receipt):
                originals.mkdir()
                atomic_json(originals/'terminal-return.json',receipt['terminal'])
                atomic_json(originals/'metrics.json',{})

            def accept(directory, ordinal, *args, **kwargs):
                self.assertTrue((directory/'CASE_TIMING.json').exists())
                archived[ordinal]=True
                return {'ordinal':ordinal}

            with (patch('scripts.pf1_run_regular_abba.extract_return', side_effect=extract),
                  patch('scripts.pf1_run_regular_abba.verify_regular_return', return_value={'verified':True})):
                result=run_cases(output,{},'plan',[{'return_archive_max_bytes':99}]*4,connection,lambda *a: None,
                                 deadline=time.time()+15900,clock_domain='fixture',compare=accept)
            self.assertEqual([row['ordinal'] for row in result],[1,2,3,4])
            self.assertEqual(len(list(output.glob('*/COST.json'))),4)
