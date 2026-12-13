"""Derive a separate fixed-panel driver while retaining ORIGINAL B PPO math."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, sha256, utcnow


def replace_one(value, old, new):
    if value.count(old) != 1:
        raise ValueError('Reviewed inherited source site changed: ' + old[:80])
    return value.replace(old, new, 1)


def main():
    folder = ROOT / 'research/autonomy/activations/PB1-public-replay-20261109/native-candidates'
    records = {}
    for name in ('train', 'gpu_checks'):
        source = ROOT / 'ptcg_lab' / ('tr17_' + name + '.py')
        target = ROOT / 'ptcg_lab' / ('pb1_' + name + '.py')
        if target.exists():
            raise FileExistsError('Never replace a previously executed candidate silently')
        value = source.read_text(encoding='utf-8-sig').replace('TR17', 'PB1')
        for suffix in ('framework', 'outbox', 'gpu_checks', 'checkpoint_reserve'):
            value = value.replace('tr17_' + suffix, 'pb1_' + suffix)
        if name == 'train':
            value = replace_one(value, 'from .tr17_selfplay import PB1League as League', 'from .pb1_league import PB1League as League')
            value = replace_one(value,
                "    if config.get('hypothesis_id')!='PB1' or config['target_decisions']!=939120:\n        raise ValueError('Prospective driver is limited to the directly authorized PB1 endpoint')",
                "    from .pb1_prepare import validate_training\n    validate_training(config,config['PB1_arm'])")
            value = value.replace("saved['unique_PPO_trained_decisions']!=839120", "saved['unique_PPO_trained_decisions']!=0")
            value = value.replace('torch.cuda.manual_seed_all(2026110400)', "torch.cuda.manual_seed_all(config['seed'])")
            value = value.replace("'seed':2026110400", "'seed':config['seed']")
            value = value.replace("config['PB1_arm']=='B'", "config['PB1_arm'] in ('C','D')")
            start = value.index("                if sampling_probe['active'] and config['PB1_arm'] in ('C','D'):")
            end = value.index("                if engineering_step and config['PB1_arm'] in ('C','D')", start)
            value = value[:start] + value[end:]
            old = "                selected_entry=next(e for e in league.entries if e['id']==assignment['opponent_id'])\n                if sha256(league.member_path(selected_entry))!=assignment['opponent_snapshot_sha256']:\n                    raise ValueError('Frozen self opponent changed during whole BO3')"
            new = "                selected_spec=next(e for e in league.config['fixed_opponents'] if e['id']==assignment['opponent_id'])\n                for name,digest in selected_spec['files'].items():\n                    if sha256(source/selected_spec['path']/name)!=digest:\n                        raise ValueError('Frozen policy-plus-deck opponent changed during BO3')"
            value = replace_one(value, old, new)
            value = replace_one(value,
                "'fork_parent_proof','fork_parent_model_object','fork_parent_rng_semantic_sha256','new_sampling_seed','model_schema') if k in saved}",
                "'fork_parent_proof','fork_parent_model_object','fork_parent_rng_semantic_sha256','new_sampling_seed','model_schema',\n            'PB1_role','parent_lineage_effective_unique','parent_lineage_model_revision','parent_full_state_audit',\n            'original_parent_Adam_preserved_in_archive_not_used_by_new_stage','optimizer_initialization',\n            'sealed_BC_source','PPO_effective_unique_credit_from_BC') if k in saved}")
        target.write_text(value, encoding='utf-8')
        records[target.relative_to(ROOT).as_posix()] = {'source': source.relative_to(ROOT).as_posix(),
            'source_sha256': sha256(source), 'initial_candidate_sha256': sha256(target)}
    atomic_json(folder / 'DERIVED_PPO_CANDIDATES.json', {'at': utcnow(), 'sources': records,
        'PPO_math_modules_unchanged': ['tr17_rl_core', 'tr17_transaction', 'tr17_policy_extensions',
                                     'tr17_sampling', 'tr17_reference_core', 'tr17_fp32_norm'],
        'fixed_policy_plus_deck_panel_replaces_arm_dependent_selfplay': True,
        'candidate_only_no_shared_dispatch_or_job_registration': True,
        'real_GPU_native_full_input_and_cold_acceptance_pending': True})
    print({'separate_PPO_candidates': len(records), 'model_or_optimizer_steps': 0})


if __name__ == '__main__':
    main()
