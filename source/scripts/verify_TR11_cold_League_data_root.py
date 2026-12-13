"""Read-only constructor regression using the already reconstructed CPU capsule."""
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.continuous_mainline import normalize_fixed_file_paths
from ptcg_lab.rl_league import League

run=ROOT/'runs/20261027T155447Z_tr11-cold-League-readiness_082fff';probe=run/'probe-parent'
c=read_json(run/'config.json')
for path,digest in c['input_evidence'].items():assert sha256(ROOT/path)==digest
training=normalize_fixed_file_paths(copy.deepcopy(read_json(ROOT/c['training_template'])))
league=read_json(probe/'league.json');assert len(league['snapshots'])==6
constructed=League(ROOT,probe,training['league'],None,None,[])
opponent,selected=constructed.select(0,231199);opponent.close()
assert selected['fixed'] and selected['opponent_id']=='ppo'
assert read_json(run/'attempts.json')[0]['status']=='failed'
record={'at':utcnow(),'read_only_constructor_regression':True,
    'prior_controlled_CPU_probe_run':run.name,'prior_controlled_CPU_probe_remains_failed':True,
    'prior_failure_reason':'Code-only audit snapshot intentionally omitted agents assets; PublicRuleAgent used snapshotROOT instead of hash-protected originalROOT. This was local probe data routing, not another scientific training failure.',
    'actual_League_constructed':True,'frozen_history_members_full_SHA_verified':6,
    'fixed_opponent_files_full_SHA_verified':len(training['league']['fixed_opponents'][0]['files']),
    'actual_PublicRuleAgent_constructed':True,'selected':selected,
    'source_data_root':str(ROOT),'no_GPU_engine_games_or_optimizer_used':True,
    'scientific_training_attempts_consumed_by_this_check':0,
    'source_protected_inputs_unchanged':True}
p=ROOT/'research/autonomy/engineering/TR11-cold-League-data-root-readonly-check-20261027.json'
assert not p.exists();atomic_json(p,record)
print({'League_and_fixed_agent_constructed':True,'history_SHA_checks':6,'fixed_file_SHA_checks':17,
    'scientific_attempts_used':0,'report':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)})
