"""Train the shared HS3 value head under the PF1 fixed-pool background service."""
from pathlib import Path
import copy
import os
import random
import shutil
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
import numpy as np
import torch
from torch.nn import functional as F
from ptcg_lab import server_workspace
from ptcg_lab.fixed_cuda import FixedCUDA, gpu_plan
from ptcg_lab.hs3_parallel_head import branch_head, global_batches, groups_by_bo3, ParallelBranchHead
from ptcg_lab.hs3_training_contract import read_bound, verify_admission
from ptcg_lab.io import read_json, sha256, utcnow
from ptcg_lab.pf1_background import durable_json, invocation, sync_path
from ptcg_lab.pf1_capacity_scan import scan_logical_bytes
from ptcg_lab.pf1_checkpoint import capture_rng, restore_rng
from ptcg_lab.pf1_cpu_quota import worker_cpu_receipt
from ptcg_lab.server_workspace import observed_bytes, owned_root
from ptcg_lab.tensor_io import atomic_torch_save


def optimizer(model):
    return torch.optim.Adam(model.parameters(), lr=3e-4, eps=1e-5)


def max_difference(left, right):
    if isinstance(left, dict):
        assert left.keys() == right.keys()
        return max((max_difference(left[k], right[k]) for k in left), default=0.)
    if isinstance(left, (tuple, list)):
        assert len(left) == len(right)
        return max((max_difference(a, b) for a, b in zip(left, right)), default=0.)
    if torch.is_tensor(left):
        return float((left.detach().cpu()-right.detach().cpu()).abs().max())
    assert left == right
    return 0.


def cpu_reference_step(model, opt, batch):
    x = torch.stack([row['x'] for row in batch])
    y = torch.tensor([row['y'] for row in batch], dtype=torch.float32)
    opt.zero_grad(set_to_none=True)
    loss = F.binary_cross_entropy_with_logits(model(x).squeeze(-1), y)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
    opt.step()
    return float(loss.detach())


def main():
    p = read_json(sys.argv[1])
    scope = verify_admission(ROOT, p)
    project = owned_root(p['project_root'], p['project_id'])
    job = Path(p['job'])
    assert ROOT == job/'control' and sys.prefix == str(project/'.venv')
    identity = invocation(job)
    durable_json(job/'parallel-worker-identity.json', identity)
    durable_json(job/'HS3_CPU_RESOURCE_RECEIPT.json', worker_cpu_receipt(p, identity))
    os.environ['PTCG_JOB_DEADLINE_UNIX'] = str(p['deadline_unix'])
    protocol = read_json(read_bound(ROOT,p['protocol']))
    assert protocol['capacity_census_profile'] == 'single_stat_candidate'
    # Match the accepted ABBA path, limited to this private service process.
    server_workspace.logical_bytes = scan_logical_bytes
    corpus = torch.load(read_bound(ROOT,p['dataset']), map_location='cpu', weights_only=True)
    assert corpus['schema'] == 'HS3_train_public_branches_v1'
    rows = corpus['rows']
    groups = groups_by_bo3(rows)
    assert len(rows) == protocol['train_branch_rows'] and sorted(groups) == protocol['train_replay_SHAs']
    width = protocol['feature_width']
    for row in rows:
        assert row['x'].shape == (width,) and torch.isfinite(row['x']).all() and 0 <= row['y'] <= 1
        assert row['label_kind'] in ('native_simulated_terminal', 'frozen_HS2_simulated_leaf')
    seed = protocol['train_seed']
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    initial = branch_head(width)
    cuda = FixedCUDA(gpu_plan(p), read_bound(ROOT, p['parallel_arena_library']))
    cuda.verify_probe_tensors()
    models = []
    for index in range(len(p['parallel_gpus'])):
        with cuda.scope(index):
            models.append(copy.deepcopy(initial).to(f'cuda:{index}'))
    cuda.verify(force=True, phase='HS3 replica allocation')
    opt = optimizer(models[0])
    learn = ParallelBranchHead(models, opt, scope=cuda.scope)
    profile = p['hs1_storage_profile']
    last_scan = 0.
    last_point = time.monotonic()
    point_dir = job/'hs3-checkpoints'
    point_dir.mkdir()

    def health():
        nonlocal last_scan
        if time.time() >= p['work_deadline_unix']:
            raise TimeoutError('HS3 optimization work limit reached')
        if time.monotonic()-last_point >= 740:
            raise TimeoutError('No durable HS3 state before checkpoint reserve')
        cuda.verify()
        if time.monotonic()-last_scan >= 60:
            used, _, _ = observed_bytes(project, profile, completion_cache=True)
            if used+16*2**20 > profile['hard_max_bytes'] or shutil.disk_usage(project).free < 20*2**30+16*2**20:
                raise OSError('HS3 archive runway exhausted')
            last_scan = time.monotonic()

    def batches(epoch):
        return global_batches(rows, target=protocol['train_global_batch_target'], epoch=epoch, seed=seed, ranks=len(models))

    base_parameters = copy.deepcopy(initial.state_dict())
    start_rng = capture_rng()
    audits = []
    amounts = [0] * len(models)
    completed = 0
    generation = 0
    cursor = [0,0]

    def checkpoint(cursor, last_batch):
        nonlocal generation, last_point
        generation += 1
        file = point_dir/f'{generation:06}.pt'
        binding = {'scope':p['hs3_contract'], 'protocol':p['protocol'], 'data':p['dataset'], 'parallel_gpus':p['parallel_gpus']}
        atomic_torch_save(file, {'schema':'HS3_shared_value_complete_state_v1', 'binding':binding,
            'model':models[0].state_dict(), 'Adam':opt.state_dict(), 'RNG':capture_rng(),
            'next_epoch_batch':cursor,'optimizer_steps':completed,'effective_work_by_rank':amounts,
            'audit_steps':audits}, replace=False)
        fingerprint = sha256(file)
        sync_path(file); sync_path(point_dir)
        last_point = time.monotonic()
        receipt = {'at':utcnow(),'generation':generation,'state_file':file.name,'SHA256':fingerprint,'bytes':file.stat().st_size,
                   'optimizer_steps':completed,'next_epoch_batch':cursor,'parallel_gpus':p['parallel_gpus'],
                   'effective_work_by_rank':amounts,'last_batch':last_batch,'service_identity':identity,
                   'server_durable':True,'local_archive_pending':True}
        durable_json(point_dir/f'{generation:06}.json',receipt)
        durable_json(job/'HS3_PROGRESS.json',receipt)

    try:
        resume = p.get('resume')
        if resume:
            proof = read_json(read_bound(ROOT, resume['durable_receipt']))
            assert proof['server_durable'] and proof['SHA256'] == resume['state']['sha256']
            point = torch.load(read_bound(ROOT, resume['state']), map_location='cpu', weights_only=False)
            assert point['schema'] == 'HS3_shared_value_complete_state_v1'
            for key, expected in (('protocol',p['protocol']), ('data',p['dataset']), ('parallel_gpus',p['parallel_gpus'])):
                assert point['binding'][key] == expected
            completed, cursor = point['optimizer_steps'], point['next_epoch_batch']
            amounts, audits = point['effective_work_by_rank'], point['audit_steps']
            assert proof['optimizer_steps'] == completed == len(audits)
            assert proof['next_epoch_batch'] == cursor
            expected_history = [(epoch,i,[r['id'] for r in batch]) for epoch in range(cursor[0]+1)
                                if epoch < protocol['train_epochs'] for i,batch in enumerate(batches(epoch))
                                if (epoch,i) < tuple(cursor)]
            assert expected_history == [(audit['epoch'],audit['batch'],audit['unique_ids']) for audit in audits]
            with cuda.scope(0):
                models[0].load_state_dict(point['model'])
                opt.load_state_dict(point['Adam'])
            restore_rng(point['RNG'])
            assert not max_difference(point['model'],models[0].state_dict())
            assert not max_difference(point['Adam'],opt.state_dict())
            durable_json(job/'HS3_EXACT_RESTORE.json', {'at':utcnow(),'original':resume,'next_epoch_batch':cursor,
                'optimizer_steps':completed,'previous_data_ids_exact':True,'primary_Adam_and_model_exact':True})
        else:
            fixture = batches(0)[0]
            reference = copy.deepcopy(initial)
            reference_opt = optimizer(reference)
            reference_loss = cpu_reference_step(reference, reference_opt, fixture)
            actual = learn.branch_step(fixture,health,lambda:cuda.verify_allocations(phase='HS3 inline difference'))
            weight_error = max_difference(reference.state_dict(), models[0].state_dict())
            adam_error = max_difference(reference_opt.state_dict(), opt.state_dict())
            assert max(weight_error, adam_error, abs(reference_loss-actual['loss'])) <= 5e-6
            durable_json(job/'HS3_INLINE_GPU_DIFFERENCE.json',{'at':utcnow(),'same_input':True,'reference_loss':reference_loss,
                'actual':actual,'model_max_abs':weight_error,'Adam_max_abs':adam_error,'science_credit':0})
            with cuda.scope(0):
                models[0].load_state_dict(base_parameters)
            opt.state.clear()
            restore_rng(start_rng)
        checkpoint(cursor, None)
        for epoch in range(cursor[0], protocol['train_epochs']):
            schedule = batches(epoch)
            for index, batch in enumerate(schedule):
                if (epoch,index) < tuple(cursor):
                    continue
                before = max((int(item['step']) for item in opt.state.values()), default=0)
                result = learn.branch_step(batch,health,lambda:cuda.verify_allocations(phase='HS3 supervised update'))
                assert {int(item['step']) for item in opt.state.values()} == {before+1}
                completed += 1
                for rank, count in enumerate(result['rows_per_device']):
                    amounts[rank] += count
                audits.append({'epoch':epoch,'batch':index,'unique_ids':[r['id'] for r in batch],**result})
                after = [epoch,index+1] if index+1<len(schedule) else [epoch+1,0]
                if completed <= 2 or time.monotonic()-last_point >= 240 or after[1]==0:
                    checkpoint(after,result)
    finally:
        learn.close()
    file = job/'HS3_COMPLETE.json'
    durable_json(file, {'at':utcnow(),'complete':True,'latest':read_json(job/'HS3_PROGRESS.json'),
                        'fit_rows':len(rows),'train_BO3':len(groups),'optimizer_steps':completed,
                        'effective_work_by_rank':amounts,'authority':scope['authority']})
    deployment = job/'HS3_DEPLOYMENT.pt'
    atomic_torch_save(deployment, {'schema':'HS3_deployment_shared_branch_head_v1',
        'protocol':p['protocol'],'model':{name:value.detach().cpu() for name,value in models[0].state_dict().items()}},
        replace=False)
    sync_path(deployment)
    package = job/'artifacts.zip'
    with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for source in [deployment,*point_dir.iterdir(),*job.glob('HS3_*.json')]:
            archive.write(source, source.relative_to(job).as_posix())
    sync_path(package); sync_path(job)


if __name__ == '__main__':
    main()
