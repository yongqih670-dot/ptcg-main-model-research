"""Exercise the real local-return path with archived BO3 and simulated service replies."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import SERVER_SCHEMA, verify_rollout
from ptcg_lab.pf1_regular_return import pack_regular
from scripts.pf1_compare_regular import ORDER, summarize
from scripts.pf1_e2e_worker import REGULAR_UPDATE
from scripts.pf1_representative_baseline import SOURCE
from scripts.pf1_run_regular_abba import run_cases


FIRST_SERIES = 688
PAST_GENERATIONS = (20, 28)


def archived_points():
    out = []
    for generation in PAST_GENERATIONS:
        folder = SOURCE / 'prediction-recovery' / f'{generation:06}'
        path = folder/'state.pt'
        receipt = read_json(folder/'LOCAL_FULL_ACK.json')['full_state']
        if sha256(path) != receipt['sha256']:
            raise ValueError('Original rehearsal checkpoint SHA differs')
        out.append(torch.load(path,map_location='cpu',weights_only=False))
    if out[0]['state']['cursor'] != FIRST_SERIES or out[1]['state']['cursor'] != 725:
        raise ValueError('Historical rehearsal window differs')
    return out


def copy_real_BO3(folder, historic_rows):
    archive_rows, pending = [], []
    for original in historic_rows:
        sid = original['series_id']
        source = ROOT/original['canonical_path']
        encoded = folder/'control/native-pilot-output/rollouts'/f'{sid:06}.pt.gz'
        raw = folder/'rollouts-original'/f'{sid:06}.pt'
        encoded.parent.mkdir(parents=True,exist_ok=True)
        raw.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,encoded)
        with gzip.open(encoded,'rb') as stream:
            decoded = stream.read()
        raw.write_bytes(decoded)
        verify_rollout(encoded,original,raw)
        row = {**original, 'relative_path':encoded.relative_to(folder).as_posix(),
               'original_source_relative_path':raw.relative_to(folder).as_posix()}
        archive_rows.append(row)
        content = torch.load(io.BytesIO(decoded),map_location='cpu',weights_only=False)
        pending.extend(decision for trajectory in content['trajectories'] for decision in trajectory['decisions'])
    if len(pending)!=8265:
        raise ValueError('Historical rehearsal did not contain exactly 8265 decisions')
    return archive_rows,pending


def terminal_case(folder, historical, parameters, identity):
    atomic_json(folder/'parameters.json',parameters)
    before,after = historical
    rows,pending = copy_real_BO3(folder,after['state']['rollouts_manifest'][688:725])
    for row in rows:
        atomic_json(folder/'rollout-server-receipts'/f"{row['series_id']:06}.json",
                    {'schema':SERVER_SCHEMA,'identity':identity,'rollout_object':row,'local_ACK_created':False})
    end = after['state']['updates'][-1]
    steps = [{**step,'decisions':step['count']} for step in end['logs']]
    update = {'first_epoch_successful_unique_identities':end['first_epoch_successful_unique_identities'],
              'logs':steps,'early_KL_stop':end['early_KL_stop']}
    parity = {'decisions':8265,'tolerance':1e-4,'scope':'full-distribution-value-complete-game-replay'}
    binding = {'scope':REGULAR_UPDATE,'capacity_census_profile':parameters['capacity_census_profile']}
    cpu_fixture = 0.001
    cold = []
    for generation,original in enumerate(historical,1):
        first = generation==1
        state = {**original['state'],'pending':pending if first else [],'rollouts_manifest':rows,
                 'effective_unique':0 if first else 8265,'cursor':725,'updates':[] if first else [update]}
        payload = {**original,'state':state,'binding':binding,'generation':generation,
                   'sampling_active_partial_BO3_not_adopted':False}
        path = folder/'prediction-checkpoints'/f'{generation:06}.pt'
        path.parent.mkdir(parents=True,exist_ok=True)
        torch.save(payload,path)
        descriptor = {'binding':binding,'generation':generation,'checkpoint_bytes':path.stat().st_size,'checkpoint_sha256':sha256(path)}
        compressed = path.with_suffix('.zip')
        with zipfile.ZipFile(compressed,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as packed:
            packed.write(path,'state.pt')
            packed.writestr('descriptor.json',json.dumps(descriptor))
        bundle = {'generation':generation,'relative_path':compressed.relative_to(folder).as_posix(),
                  'sha256':sha256(compressed),'bytes':compressed.stat().st_size,'descriptor':descriptor}
        atomic_json(folder/'prediction-server-receipts'/f'{generation:06}.json',
                    {'schema':SERVER_SCHEMA,'identity':identity,'local_ACK_created':False,'bundle':bundle})
        record = {'identity':identity,'pid':1+generation,'generation':generation,'model_Adam_all_RNG_exact':True,
                  'state_sha256':descriptor['checkpoint_sha256'],'full_input_parity':parity if first else None}
        atomic_json(folder/f'cold-restore-{generation:06}.json',record)
        cold.append(record)
    terminal = {'identity':identity,'terminal_and_empty':True,'properties':{'Result':'success','ExecMainStatus':'0',
                'ExecMainStartTimestampMonotonic':'1000','ExecMainExitTimestampMonotonic':'2000'}}
    atomic_json(folder/'terminal-return.json',terminal)
    atomic_json(folder/'metrics.json',{'service_identity':identity,'complete':True,'science_credit':0,'scope':REGULAR_UPDATE,
                'archive_rows':rows,'cold_recovery_generations':[1,2],'checkpoint_generations':2,'completed_BO3':len(rows),
                'complete_decisions':len(pending),'unique_first_epoch_decisions':8265,'natural_overshoot':73,
                'PPO_steps':steps,'KL_stop':end['early_KL_stop'],'input_parity':parity,
                'capacity_census_profile':parameters['capacity_census_profile']})
    atomic_json(folder/'phase-timing-main.json',{'pid':1,'exclusive_partition_residual_seconds':0})
    atomic_json(folder/'REGULAR_LIFECYCLE.json',{'identity':identity,'native_pid':1,'complete':True,'cold_restores':cold,
                'GPU_workload_has_scientific_credit':False,'CPU_process_and_child_seconds':cpu_fixture})
    return terminal


def rehearsal(root, historical, *, corrupt_ordinal=None):
    # The fixture exists only in this local harness and cannot enter main().
    authority = {'schema':'PF1_representative_forward_authorization_v1','approved_by_user':True,
                 'direct_message_id':'00000000-0000-0000-0000-12b9377cbe7e','bounds_sha256':'0'*64,
                 'GPU_seconds_per_case':3000,'GPU_device_seconds_total':12000,'CPU_only_wall_seconds_total':3900,
                 'wall_seconds_total':15900,'server_capacity_GiB':409,'cases':list(ORDER),'formal_enablement':False}
    digest = hashlib.sha256(json.dumps(authority,sort_keys=True,ensure_ascii=False,separators=(',', ':')).encode()).hexdigest()
    profiles = {'baseline':{'parameters':{'capacity_census_profile':'legacy','workload':REGULAR_UPDATE}},
                'candidate':{'parameters':{'capacity_census_profile':'one_stat_scandir_v1','workload':REGULAR_UPDATE}}}
    plan = {'profiles':profiles,'cases':list(ORDER)}
    cases = [{**profiles[arm]['parameters'],'engineering_only':True,'comparison_mode':'native_e2e','CPU_cores':2,
              'job_seconds_max':3000,'representative_ordinal':index,'representative_authorization':authority,
              'representative_authorization_digest':digest,'hs1_storage_profile':{'hard_max_bytes':409*2**30,'free_reserve_bytes':20*2**30},
              'parallel_gpus':[{'index':4,'uuid':'fixture','arena_mib':4096}],'return_archive_max_bytes':136*2**20}
             for index,arm in enumerate(ORDER,1)]
    remote,output = root/'fixture-remote',root/'fixture-local'
    remote.mkdir(parents=True)
    output.mkdir()
    observed = []

    def connection(mode, case, unit, parameters, handle, directory, *_):
        ordinal = parameters['representative_ordinal']
        observed.append((mode,ordinal))
        job = remote/case
        if mode=='launch':
            identity = {'unit':unit,'invocation_id':f'{ordinal:032x}','boot_id':'local-fixture'}
            job.mkdir()
            terminal_case(job,historical,parameters,identity)
            return {'identity':identity}
        terminal=read_json(job/'terminal-return.json')
        if mode=='wait':
            return {'observation':terminal,'wait_CPU_seconds':0.001}
        return {'terminal':terminal,**pack_regular(job,job/'acceptance-return.zip',136*2**20)}

    def fetch(case, directory, package, receipt, cutoff):
        shutil.copyfile(remote/case/'acceptance-return.zip',package)
        if int(directory.name[:2])==corrupt_ordinal:
            with package.open('ab') as stream:
                stream.write(b'corrupt fixture')

    error = None
    with (patch('scripts.pf1_e2e_worker.FIRST_SERIES',FIRST_SERIES),
          patch('scripts.pf1_e2e_pilot.FIRST_SERIES',FIRST_SERIES)):
        try:
            rows=run_cases(output,plan,'simulation-only',cases,connection,fetch,deadline=time.time()+15900,clock_domain='fixture')
        except RuntimeError as exc:
            if corrupt_ordinal is None or 'Remote envelope does not match' not in str(exc):
                raise
            error=str(exc)
    result={'fixture_failure':error,'launch_order':[ordinal for mode,ordinal in observed if mode=='launch'],
            'fully_verified_returns':len(list(output.glob('*/CASE_TIMING.json'))),
            'fee_receipts_preserved':len(list(output.glob('*/COST.json')))}
    if error is None:
        if corrupt_ordinal is not None:
            raise AssertionError('Corruption unexpectedly passed')
        combined=summarize(rows)
        result.update(abba_report_generated=True,complete_BO3_each=[row['complete_BO3'] for row in combined['cases']],
                      verified_effective_unique_each=[row['unique_first_epoch_decisions'] for row in combined['cases']])
    else:
        if result['launch_order']!=list(range(1,corrupt_ordinal+1)) or result['fully_verified_returns']!=corrupt_ordinal-1:
            raise AssertionError('Failure released the next case or lost verified receipts')
        outcome=read_json(output/f'{corrupt_ordinal:02}-{ORDER[corrupt_ordinal-1]}'/'FAILED_STOPPED.json')
        if outcome['GPU_charge_pending']:
            raise AssertionError('Already archived terminal cost became pending')
    return result


def main(output):
    if output.exists():
        raise FileExistsError(output)
    started,started_cpu=time.monotonic(),time.process_time()
    torch.set_num_threads(1)
    historic=archived_points()
    with TemporaryDirectory(dir=ROOT/'tmp',prefix='pf1-rehearsal-') as directory:
        simulated=rehearsal(Path(directory)/'success',historic)
        interrupted=rehearsal(Path(directory)/'corrupt-third',historic,corrupt_ordinal=3)
    record={'at':utcnow(),'status':'LOCAL_ABBA_REHEARSAL_PASS','source_run':SOURCE.name,
            'historical_series_range':[688,724],'historical_recovery_generations':list(PAST_GENERATIONS),
            'service_and_recovery_receipts_simulated':True,'archive_bytes_and_verification_real':True,
            'real_GPU_device_seconds':0,'server_contact':False,'scientific_credit':0,
            'complete_control_path':simulated,'intentional_corrupt_return':interrupted,
            'local_CPU_seconds':time.process_time()-started_cpu,'local_wall_seconds':time.monotonic()-started,
            'whole_training_speed_claim':False}
    atomic_json(output,record)
    print(json.dumps(record))


if __name__=='__main__':
    main(Path(sys.argv[1]))
