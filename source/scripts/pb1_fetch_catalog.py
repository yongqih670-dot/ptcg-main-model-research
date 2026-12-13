"""Read official public metadata/manifests through the existing Kaggle client."""
import argparse
import csv
import json
import os
import re
from pathlib import Path
import sys
import time

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, sha256, utcnow


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--config', type=Path)
    a = p.parse_args()
    deadline = float(os.environ['PTCG_PB1_DEADLINE'])
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    config = json.loads(a.config.read_text(encoding='utf-8')) if a.config else {}
    cache = ROOT / config['reuse_catalog_run'] if config.get('reuse_catalog_run') else None
    datasets = {}
    if cache:
        datasets = {d['ref']: d for d in json.loads((cache / 'official-dataset-index.json').read_text(encoding='utf-8'))['datasets']}
    for page in ([] if cache else range(1, 5)):
        if time.time() > deadline - 30:
            raise TimeoutError('Catalog deadline')
        rows = api.dataset_list(search='PTCG AI Battle Challenge Playground Episodes', user='kaggle', sort_by='updated', page=page)
        if not rows:
            break
        for item in rows:
            d = item.to_dict()
            ref = d.get('ref', getattr(item, 'ref', ''))
            if ref.startswith('kaggle/the-pokemon-company-ptcg-ai-battle-challenge-playground-episodes-'):
                datasets[ref] = d
    atomic_json(a.output / 'official-dataset-index.json', {'at': utcnow(), 'datasets': list(datasets.values()), 'selection': 'official Kaggle owner, date index; no leaderboard filtering'})
    ordered = sorted(ref for ref in datasets if re.search(r'episodes-\d{4}-\d{2}-\d{2}$', ref))
    if not ordered:
        raise RuntimeError('No official replay datasets')
    # Eight dates across the available range, including the newest source.
    chosen = sorted({ordered[round(i * (len(ordered) - 1) / 7)] for i in range(8)})
    if config.get('exact_dates'):
        dates=config['exact_dates']
        if not isinstance(dates,list) or not 1<=len(dates)<=8 or len(set(dates))!=len(dates):
            raise ValueError('A bounded exact official date list is required')
        by_day={ref[-10:]:ref for ref in ordered}
        if any(day not in by_day for day in dates):
            raise ValueError('A requested official date is absent from the pinned public catalog')
        chosen=[by_day[day] for day in dates]
    manifests = []
    last_request=0.
    for ref in chosen:
        if time.time() > deadline - 30:
            raise TimeoutError('Manifest deadline')
        day = ref[-10:]
        folder = a.output / 'manifests' / day
        folder.mkdir(parents=True, exist_ok=True)
        prior = cache / 'manifests' / day / 'manifest.csv' if cache else None
        if prior and prior.exists():
            import shutil
            shutil.copyfile(prior, folder / 'manifest.csv')
        else:
            interval=float(config.get('minimum_request_interval_seconds',0))
            if not 0<=interval<=3:raise ValueError('Bounded metadata request pacing required')
            delay=max(0.,last_request+interval-time.monotonic())
            if delay:time.sleep(delay)
            last_request=time.monotonic()
            api.dataset_download_file(ref, 'manifest.csv', path=str(folder), quiet=True)
        path = folder / 'manifest.csv'
        if not path.exists():
            raise RuntimeError('Expected official uncompressed manifest missing')
        if path.stat().st_size > 16 * 2**20:
            raise ValueError('Metadata size cap')
        with path.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        manifests.append({'date': day, 'source': ref, 'manifest': str(path.relative_to(ROOT)), 'sha256': sha256(path), 'episodes': len(rows), 'raw_bytes': sum(int(r['size_bytes']) for r in rows), 'columns': list(rows[0]) if rows else []})
        atomic_json(a.output / 'catalog-progress.json', {'at': utcnow(), 'manifests': manifests})
        print(json.dumps(manifests[-1]), flush=True)
    atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': True, 'official_dates_found': len(datasets), 'manifests': manifests, 'raw_episodes_available_before_dedup': sum(d['episodes'] for d in manifests), 'training_started': False})


if __name__ == '__main__':
    main()
