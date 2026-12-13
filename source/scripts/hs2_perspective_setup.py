"""Recover and preregister the actual HS2 search scoring bytes for a local audit."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, priority, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import LOCK, idle

ORIGINAL = ROOT/'runs/20261117T163641Z_hs2-search_native_805918'
BASE = AUTONOMY/'activations/HS2-scale-prediction-20261116'
STUDY = BASE/'perspective-20261128'
GOAL_CREATED = 1795877297
OPPONENTS = ('shared-ddb0c0c25290', 'shared-888f4a92d894', 'shared-7ae2b36fb609',
             'PB1-heldout-stock-grass', 'shared-27d93fec501f', 'PB1-heldout-parent-kangaskhan',
             'PB1-heldout-lucario', 'PB2-established-archaludon')
ARCHIVE_OVERRIDES = {
    'ptcg_lab/opponent_hand_search.py': '20261116T191954Z_hs2-profile_b37943',
    'ptcg_lab/public_agent.py': '20261116T191954Z_hs2-profile_b37943',
    'ptcg_lab/hand_belief.py': '20261115T145014Z_hs1-label_audit_66398b',
    'ptcg_lab/hs1_replay_labels.py': '20261115T145014Z_hs1-label_audit_66398b',
    'ptcg_lab/evaluate.py': '20261117T161949Z_hs2-search_native_524037',
}
FILE_OVERRIDES = {'ptcg_lab/tr17_memory_agent.py':
    'releases/validation/pb2-four-model-ladder-20261114/D/contents/ptcg_lab/tr17_memory_agent.py'}


def recover(capsule, schedule, overlay, predictor):
    model_root = schedule['policies']['S0']['path'] + '/'
    expected = {r['path']: r for r in capsule['files']}
    materialized = []
    authority = dict(FILE_OVERRIDES)
    for name, run in ARCHIVE_OVERRIDES.items():
        authority[name] = f'runs/{run}/frozen-inputs.zip'
    names = [name for name in expected if (name.startswith('ptcg_lab/') and name.endswith('.py'))
             or name.startswith(model_root) or name == predictor['path'] or name == 'ptcg_lab/public_cg/metadata.json']
    critical = ('__init__.py', 'agents.py', 'hs1_search_agent.py', 'hs2_search_agent.py', 'opponent_hand_search.py',
                'hand_belief.py', 'learned_hand.py', 'hs2_predictor.py', 'hs2_model.py', 'hs2_features.py',
                'hs2_examples.py', 'replay_data.py', 'tr17_rl_core.py', 'tr17_memory_agent.py', 'public_agent.py', 'evaluate.py')
    for name in names:
        entry = expected[name]
        source = ROOT/authority.get(name, name)
        if source.suffix == '.zip':
            with ZipFile(source) as archive:
                data = archive.read('blobs/' + entry['sha256'])
        elif source.is_file():
            data = source.read_bytes()
        else:
            data = b''
        if hashlib.sha256(data).hexdigest() != entry['sha256'] or len(data) != entry['bytes']:
            if name in {f'ptcg_lab/{p}' for p in critical} or name.startswith(model_root) or name == predictor['path']:
                raise ValueError(f'Missing original runtime byte identity: {name}')
            continue
        dest = overlay/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as stream:
            stream.write(data)
        materialized.append({'original_path': name, 'source': source.relative_to(ROOT).as_posix(), 'copy': ref(dest)})
    if any(not (overlay/'ptcg_lab'/name).is_file() for name in critical):
        raise ValueError('Original search core is incomplete')
    return materialized


def register():
    start = time.monotonic()
    with exclusive(LOCK):
        s = read_json(AUTONOMY/'state.json'); idle(s)
        phase = s['forward_phases']['HS4']
        hs2 = s['forward_phases']['HS2']
        if 'hs2_perspective' in phase or phase['action_losses']['goal']['status']!='complete':
            raise ValueError('Expected one new perspective diagnostic after the previous closure')
        schedule_ref = hs2['search_schedule']
        schedule = read_json(verify(schedule_ref))
        template = read_json(verify(hs2['search_template']))
        predictor = template['predictor']
        verify(predictor)
        original_config = read_json(ORIGINAL/'SOURCE_INPUTS.json')
        verify({'path':(ORIGINAL/'frozen-inputs.zip').relative_to(ROOT).as_posix(), 'sha256':original_config['zip_sha256']})
        archive_ref = {'path':(ORIGINAL/'artifacts.zip').relative_to(ROOT).as_posix(),
                       'sha256':read_json(ORIGINAL/'ARTIFACT_DOWNLOAD.json')['sha256']}
        verify(archive_ref)
        if original_config['parameters']['schedule'] != schedule_ref or original_config['parameters']['candidate_id']!='S2':
            raise ValueError('Archive does not belong to the original S2 job')
        STUDY.mkdir()
        overlay = STUDY/'frozen-runtime'
        files = recover(original_config, schedule, overlay, predictor)
        actual = BASE/'search/native-S2'
        ledger = {r['series_id']:r for r in read_series(actual/'series.jsonl')}
        if len(ledger)!=410 or not read_json(verify(hs2['search_result']))['complete']:
            raise ValueError('Incomplete historical S2 comparison')
        subjects, hashes = [], []
        with ZipFile(verify(archive_ref)) as archive:
            by_name = {Path(name).name:name for name in archive.namelist() if name.endswith('.json.gz')}
            official_rows = next(name for name in archive.namelist() if name.endswith('/series.jsonl'))
            if archive.read(official_rows) != (actual/'series.jsonl').read_bytes():
                raise ValueError('Original S2 journal differs from its owned archive')
            for opponent in OPPONENTS:
                for seat in (0, 1):
                    candidates = [row for row in schedule['tasks']['S2'] if row['opponent_id']==opponent and row['candidate_seat']==seat]
                    if len(candidates)!=5:
                        raise ValueError('Original diagnostic source cell is incomplete')
                    ranked = sorted(candidates, key=lambda row: priority(f'HS2-WDL:20261128:{row["series_id"]}'))[:4]
                    for row in ranked:
                        sid = row['series_id']; scored = ledger[sid]
                        if scored['candidate_id']!='S2' or scored['candidate_seat']!=seat or scored['opponent_id']!=opponent or scored['statuses']!=['DONE','DONE']:
                            raise ValueError('Original row identity changed')
                        identity = scored['identities'][seat]
                        if identity['posterior_mode']!='learned' or identity['predictor_sha256']!=predictor['sha256'] or identity['base']['model_sha256']!=schedule['policies']['S0']['model_sha256']:
                            raise ValueError('Wrong actual search and predictor identity')
                        name = f'episode-{sid:05d}.json.gz'
                        member = archive.read(by_name[name]); digest = hashlib.sha256(member).hexdigest()
                        source = verify({'path':(actual/name).relative_to(ROOT).as_posix(),'sha256':digest})
                        subjects.append({**row,'source':ref(source),'official_result':scored['result'],
                              'rewards':scored['rewards'], 'games':scored['games']})
                        hashes.append(digest)
        if len(set(hashes))!=64:
            raise ValueError('Development replays are not unique complete BO3 sources')
        model_protocol = read_json(verify(hs2['model_protocol']))
        data = read_json(verify(model_protocol['data_index']))
        exclusions = sorted({r['public_trajectory_sha256'] for r in data['sources'] if r.get('public_trajectory_sha256')})
        independent_schedule = {'A':schedule['policies']['S0'], 'source_BO3':64, 'policy_seed':2026112880,
            'opponents':[{'opponent_id':opponent, 'BO3':8, **schedule['opponents'][opponent],
                           'family':schedule['opponents'][opponent].get('family','original_HS2')} for opponent in OPPONENTS]}
        inputs = STUDY/'FROZEN_INPUTS.json'
        inventory = STUDY/'ORIGINAL_S2_SOURCES.json'
        independent = STUDY/'INDEPENDENT_SCHEDULE.json'
        atomic_json(inventory, {'original_owned_archive':archive_ref,'original_journal':ref(actual/'series.jsonl'),
                               'subjects':subjects,'sampled_without_outcome_filter':True})
        atomic_json(independent, independent_schedule)
        budget = authorize(s, 2, 7200)
        atomic_json(inputs, {'at':utcnow(),'goal_created':GOAL_CREATED,'controller':OWNER,'authority_thread':'00000000-0000-0000-0000-f0fa2d08f80e',
             'original_S2_inputs': ref(ORIGINAL/'SOURCE_INPUTS.json'), 'original_search_schedule':schedule_ref,
             'original_model_protocol':hs2['model_protocol'],'original_search_result':hs2['search_result'],
             'snapshot_root':overlay.relative_to(ROOT).as_posix(),'original_files':files,'original_S2_sources':ref(inventory),
             'independent_schedule':ref(independent),'training_validation_test_trajectory_exclusions':exclusions,
             'confirmed_budget':schedule['budget'],'ticket_limits':{'source':3600,'audit':3600},'budget':budget,
             'audit':'Two 64-BO3 cohorts with distinct source and chronological public trajectory digests. Each crosses root seat and leaf actor. Audit archived actual terminal results, replayed nonterminal positions against factual game winners, and actual regenerated native search comparisons for a fixed public-root subset. The original CPU scorer is byte exact. Audit-only elapsed cutoff is generous to observe complete grids; the historical wall timeout remains in any conditional BO3 strength run. Report Windows versus original Linux branch runtime and RNG limitations.',
             'admission':'Only a reproducible semantic mismatch against independent physical result or actor-trained class mapping can admit a patch. Require the same mismatch on independent sources and track it into the frozen ranking for both posterior modes. Do not infer a semantic bug from weak calibration or from different native RNG.'})
        phase['hs2_perspective']={'status':'registered','goal':{'status':'active','created_unix':GOAL_CREATED,'thread_id':OWNER},
                                  'protocol':ref(inputs),'runs':[],'baseline_budget':dict(s['budget_used'])}
        s['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-start)/3600
        s['budget_used']['new_workspace_artifacts_gib'] += sum(p.stat().st_size for p in STUDY.rglob('*') if p.is_file())/2**30
        s.update(current_phase='HS2_PERSPECTIVE_REGISTERED',next_action='Check the original and independent source cohorts for an outcome-orientation mismatch')
        save(s)
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as stream:
            stream.write('\n\n### HS2 胜负视角复核\n\n冻结原 S2 实际运行包及对手，按四组核对终局、预测和选招。见 [冻结输入](activations/HS2-scale-prediction-20261116/perspective-20261128/FROZEN_INPUTS.json)。\n')
        print(json.dumps({'protocol':ref(inputs),'recovered_original_files':len(files),'original_BO3':len(subjects),'new_independent_BO3':64}),flush=True)


if __name__=='__main__':
    register()
