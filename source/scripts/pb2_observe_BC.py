"""Read already received BC checkpoints; no server call or fresh GPU acceptance."""
from pathlib import Path
import argparse, gzip, hashlib, io, json, sys, time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow


def main():
    began = time.monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    run = (ROOT/'runs'/args.run).resolve()
    if run.parent != ROOT/'runs':
        raise ValueError('Original project run only')
    config = read_json(run/'config.json')
    if config.get('engineering_only') or config.get('PB2_learning_role') not in ('BC','OPPONENT_BC'):
        raise ValueError('Only actual scientific main BC checkpoints')
    lease = read_json(run/'remote-job.json')
    progress = read_json(run/'progress.json')
    online = run/'online-archive'
    rows = [(p, read_json(p)) for p in (online/run.name/'acks').glob('*.json')]
    rows.sort(key=lambda item: item[1]['sequence'])
    objects = {r['sha256']: (ROOT/r['archive_root'], r['ack']) for r in config.get('local_archive_sources', [])}
    for _, row in rows:
        if row['run_id'] != run.name or row['lease_epoch'] != lease['lease_epoch']:
            raise ValueError('Original received ACK belongs to another run/lease')
        objects[row['sha256']] = (online, row)
    cache_path = run/'LIVE-BC-OBSERVATION.json'
    cache = read_json(cache_path) if cache_path.exists() else {'last_manifest_sequence': -1, 'observer_CPU_seconds_pending': 0}
    def raw_small(base, row):
        path = (base/row['archive_relative']).resolve()
        if not path.is_relative_to(ROOT) or path.is_symlink() or row['bytes'] > 4*2**20:
            raise ValueError('Only bounded original metadata is decoded by this observer')
        if sha256(path) != row['storage']['sha256']:
            raise ValueError('Encoded original checkpoint metadata differs')
        raw = gzip.decompress(path.read_bytes())
        if len(raw) != row['bytes'] or hashlib.sha256(raw).hexdigest() != row['sha256']:
            raise ValueError('Original checkpoint metadata differs')
        return raw
    for ack_path, ack in rows:
        if ack['sequence'] <= cache['last_manifest_sequence'] or not ack['object'].startswith('objects/manifest-'):
            continue
        manifest = json.loads(raw_small(online, ack))
        point = manifest['point']
        if manifest['run_id'] != run.name or manifest['epoch'] != lease['lease_epoch']:
            raise ValueError('Original checkpoint point identity differs')
        for ref in [point['model']['object'], point['tail'], *point['references']]:
            base, original = objects[ref['sha256']]
            if original['bytes'] != ref['bytes'] or not (base/original['archive_relative']).exists():
                raise ValueError('A received point lacks its retained original ACK/object')
        import torch
        base, tail_ack = objects[point['tail']['sha256']]
        value = torch.load(io.BytesIO(raw_small(base, tail_ack)), map_location='cpu', weights_only=False)
        state = value['supervised_state']
        if state['positive_optimizer_steps'] != point['model']['state_revision'] or value['unique_PPO_trained_decisions']:
            raise ValueError('Original supervised revision or separate PPO credit differs')
        cache.update(last_manifest_sequence=ack['sequence'], durable_generation=point['generation'],
            model_revision=state['positive_optimizer_steps'], complete_BO3=state['complete_training_BO3'],
            complete_actor_games=state['complete_actor_games'], nonforced_exposures=state['nonforced_exposures'],
            finished_full_training_pass=state['finished'], native_point=point,
            manifest_ACK={'path': ack_path.relative_to(ROOT).as_posix(), 'sha256': sha256(ack_path)},
            same_model_validation_before_present=value.get('supervised_initial_validation') is not None,
            same_model_validation_after_revision=(value.get('supervised_latest_validation') or {}).get('source_model_revision'))
    cache.update(at=utcnow(), run_id=run.name, source_stage=progress['stage'],
        receiver_full_ACK_count=len(rows), no_new_server_GPU_or_engineering_test=True,
        observer_CPU_seconds_pending=cache['observer_CPU_seconds_pending']+time.monotonic()-began)
    atomic_json(cache_path, cache)
    current = progress.get('remote_progress') or {}
    print(json.dumps({k: cache.get(k) for k in ['at', 'run_id', 'durable_generation', 'model_revision', 'complete_BO3',
        'complete_actor_games', 'nonforced_exposures', 'finished_full_training_pass', 'receiver_full_ACK_count', 'source_stage']} |
        {'volatile_complete_BO3': current.get('BC_complete_training_BO3'),
         'volatile_optimizer_steps': current.get('model_state_revision'),
         'archive_bytes': [progress.get('bytes_done'), progress.get('bytes_total')]}))


if __name__ == '__main__':
    main()
