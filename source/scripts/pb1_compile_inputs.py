"""Finite data-job entrypoint for a frozen, actor-only supervised corpus shard."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import read_json
from ptcg_lab.pb1_compile import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--config', required=True, type=Path)
    args = parser.parse_args()
    if 'PTCG_PB1_DEADLINE' not in os.environ:
        raise ValueError('Supervision compilation requires the registered finite data runner')
    print(run(ROOT, read_json(args.config), args.output), flush=True)


if __name__ == '__main__':
    main()
