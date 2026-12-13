"""PTCG actor entry: fixed weights, own observation only, no networking."""
import json
import sys
from pathlib import Path
try:
    ROOT=Path(__file__).resolve().parent
except NameError:
    ROOT=Path('/kaggle_simulations/agent')
if not (ROOT/'agent-spec.json').exists():
    ROOT=Path.cwd()
sys.path.insert(0,str(ROOT))
from ptcg_lab.rl_agent import TransformerRLAgent
with (ROOT/'agent-spec.json').open(encoding='utf-8') as f:
    _SPEC=json.load(f)
_POLICY=TransformerRLAgent(_SPEC,0,0)
def agent(observation):
    return _POLICY.choose(observation)
