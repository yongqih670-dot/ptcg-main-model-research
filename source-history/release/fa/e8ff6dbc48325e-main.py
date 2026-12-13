"""Frozen PB2 public-observation CPU policy. No training or search."""
import json
import os
import sys
from pathlib import Path
os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')
try:
    ROOT = Path(__file__).resolve().parent
except NameError:
    ROOT = Path('/kaggle_simulations/agent')
if not (ROOT / 'agent-spec.json').exists():
    ROOT = Path('/kaggle_simulations/agent')
if not (ROOT / 'agent-spec.json').exists():
    ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
import torch
torch.set_num_threads(1)
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
with (ROOT / 'agent-spec.json').open(encoding='utf-8') as f:
    _SPEC = json.load(f)
_POLICY = ZoneMemoryAgent(_SPEC, 0, 0)
def agent(observation):
    return _POLICY.choose(observation)
