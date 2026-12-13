"""Validate the exact pure DM4 deployment entry on archived and fresh BO3s."""
import importlib.util
import os
from pathlib import Path
import tempfile
import time

from dm4_activate import DM3, ROOT, STAGE, exclusive, idle, load, ref, save, utcnow
from dm4_engineering_controller import publish
from dm2_release_validate import PackagedActor, materialize_package, parity
from dm3_evaluate import INCUMBENT, RULES, actor_for, incumbent, load_energy


DEST=ROOT/'releases/validation/dm4-fast-top100-ppo-20261211'


def pick_replays(arm):
    checks=[]
    for panel,size in (('A',16),('B',12),('C_DM3_D1',2)):
        cells={}
        path=STAGE/'formal'/panel/'RESULT_INDEX.json'
        for row in sorted(load(path),key=lambda value:value['task']['id']):
            task=row['task']
            if task['arm']==arm:
                cells.setdefault((task['opponent'],task['seat']),row)
        if len(cells)!=size:
            raise ValueError('Selected DM4 replay cohort needs both physical seats in every panel cell')
        checks.extend(cells.values())
    return checks


def official_series(unpacked,opponent,stderr):
    from ptcg_lab.evaluate import load_official, play_series
    folder=STAGE/'package_validation_BO3';folder.mkdir(exist_ok=True)
    engine=load_official(folder)
    rule=load_energy(RULES[INCUMBENT])
    rows=[];cache={}
    for k in range(10):
        ident=34000000+k;seat=k%2;seed=202612110900+2*k
        packed=PackagedActor(unpacked,seat,seed+seat,stderr)
        packed.name='DM4 official packaged entry';packed.identity['id']=packed.name
        try:
            resident=actor_for(opponent,1-seat,seed+1-seat,cache,rule)
            case={'candidate':{'id':packed.name},'reference':opponent['actor'],'cell_id':'DM4_packaged_vs_DM2_INCUMBENT',
                  'policy_seed':seed-2*ident,'PF1_stream_replay':True,'save_all_replays':True}
            result=play_series(engine,case,ident,folder,candidate_factory=lambda *_:packed,reference_factory=lambda *_:resident)
            if (result['candidate_seat']!=seat or result['statuses']!=['DONE','DONE'] or result['error']
                    or result['policy_invalid_count'] or result['internal_random_fallback_count'] or len(result['games']) not in (2,3)):
                raise ValueError(f'DM4 official package validation series {ident} failed')
            rows.append({'series':ref(folder/'results'/f'{ident}.json'),'replay':ref(folder/f'episode-{ident}.json.gz'),
                         'candidate_seat':seat,'outcome':result['result'],'package_CPU_seconds_by_round':dict(packed.CPU_round_seconds),
                         'maximum_framework_round_seconds':max(result['framework_round_seconds_max_observed'].values())})
        finally:
            if packed.process.poll() is None:
                packed.close()
    return rows


def validate():
    import torch
    started=time.monotonic()
    state=idle();phase=state['forward_phases']['DM4']
    if phase['status']!='all_evaluations_complete':
        raise RuntimeError('DM4 packaging needs all frozen official evaluation panels')
    torch.set_num_threads(1)
    os.environ['CUDA_VISIBLE_DEVICES']=''
    spec=importlib.util.spec_from_file_location('DM4_package',DEST/'package.py')
    package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
    archive=package.freeze()
    selected=load(STAGE/'PANEL_C_SELECTION.json')['chosen']
    files,manifest=package.verified_member_map(archive)
    if 'energy_rule.py' in files or manifest['energy_rule_enabled']:
        raise ValueError('DM4 deployment candidate must retain pure actor entry behavior')
    archive_ref=ref(archive)
    opposing=incumbent(load(DM3/'FROZEN_EVALUATION_SCHEDULE.json'))
    with tempfile.TemporaryDirectory(prefix='dm4-isolated-',dir=DEST) as name:
        unpacked=Path(name).resolve()
        if unpacked.parent!=DEST:
            raise ValueError('DM4 isolated extraction path escaped')
        materialize_package(unpacked,files)
        errors=STAGE/'PACKAGE_ISOLATED_STDERR.log'
        checks=parity(unpacked,errors,pick_replays(selected))
        parity_path=DEST/'PACKAGE_PARITY.json'
        save(parity_path,{'at':utcnow(),'exact':True,'unique_complete_replays':len(checks),'selected':selected,'archive':archive_ref,
                          'full_replays':checks,'actions_checked':sum(row['verified_legal_calls'] for row in checks),
                          'package_model_sha256':manifest['model_sha256'],'exact_D1':manifest['exact_deck_sha256'],
                          'network_and_subprocess_and_external_asset_reads_blocked_in_entry':True})
        rows=official_series(unpacked,opposing,errors)
    cpu=max(seconds for row in rows for rd,seconds in row['package_CPU_seconds_by_round'].items() if int(rd)>0)
    framework=max(row['maximum_framework_round_seconds'] for row in rows)
    if not 0<archive.stat().st_size<package.CAP_BYTES or len(checks)!=30 or len(rows)!=10 or max(cpu,framework)>=300:
        raise ValueError('DM4 release did not meet the full package parity, BO3, size or timing gate')
    receipt=DEST/'RELEASE_VALIDATION.json'
    save(receipt,{'at':utcnow(),'passed':True,'archive':archive_ref,'member_manifest':ref(DEST/'package-manifest.json'),
                  'bytes':archive.stat().st_size,'MiB':archive.stat().st_size/2**20,'selected':selected,
                  'complete_official_BO3':len(rows),'against':'DM2_INCUMBENT','full_series':rows,
                  'illegal_actions':0,'crashes':0,'timeouts':0,'random_fallbacks':0,'exact_parity':ref(parity_path),
                  'maximum_package_CPU_seconds_per_round':cpu,'maximum_framework_seconds_per_round':framework,'Kaggle_uploads':0})
    elapsed=time.monotonic()-started
    logical=sum(path.stat().st_size for folder in (DEST,STAGE/'package_validation_BO3') for path in folder.rglob('*') if path.is_file())
    phase.update(status='release_validated',release=ref(receipt),release_validation_CPU_seconds=elapsed)
    state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    state['budget_used']['new_workspace_artifacts_gib']+=logical/2**30
    publish(state,'Official entry verified; seal the DM4 report and stop with no platform upload.')
    print(load(receipt),flush=True)


if __name__=='__main__':
    with exclusive(ROOT/'research/autonomy/hs4-controller.lock'):
        validate()
