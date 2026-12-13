"""One small server CPU diagnosis; all existing scientific endpoints stay closed."""
from pathlib import Path
import argparse,os,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json
from ptcg_lab.storage_profile import ACTIVE,PROJECT
from scripts.freeze_PB2_main_scheme import ref
from pb2_hdd4_artifact_job import execute

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args();run=ROOT/'runs'/a.run
    assert os.environ['PTCG_PB2_RUN']==a.run
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111/final-BC-archive-recovery-20261114'
    path=base/'FIXED_ORIGINAL_FAILURE_OBSERVATIONS.json';data=read_json(path)
    files={p.relative_to(ROOT).as_posix():p for p in (ROOT/'ptcg_lab').rglob('*.py') if '__pycache__' not in p.parts}
    for name in ['scripts/pb2_package_isolation_worker.py','ptcg_lab/public_cg/metadata.json',path.relative_to(ROOT).as_posix()]:files[name]=ROOT/name
    for spec in [data['parent'],*data['opponents'].values()]:
        for name in spec['files']:
            file=ROOT/spec['path']/name;files[file.relative_to(ROOT).as_posix()]=file
    source=ROOT/'runs/20261113T082142Z_pb2-final_native_2c05cc/SOURCE_INPUTS.json'
    parameters={'project_root':ACTIVE,'project_id':PROJECT,'CPU_cores':1,'job_seconds_max':1800,
      'output_folder':(base/'package-isolation-proof').relative_to(ROOT).as_posix(),'fixed_observations':ref(path),
      'reserved_future_bytes':64*2**20,'source_bindings':[ref(ROOT/name) for name in ['ptcg_lab/isolated_policy.py','ptcg_lab/evaluate.py','scripts/pb2_package_isolation_worker.py',
       'ptcg_lab/public_agent.py','ptcg_lab/bc_features.py','ptcg_lab/token_features.py','ptcg_lab/tr17_memory_agent.py','ptcg_lab/tr17_rl_core.py']]}
    result=execute(ROOT,run,read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),parameters,files,
       'scripts/pb2_package_isolation_worker.py',[(base/'package-isolation-proof').relative_to(ROOT).as_posix()],
       [{'run_id':source.parent.name,'file_map':read_json(source)['files']}])
    print({'complete':result['complete'],'original_conflicts':result['original_conflicts_reproduced'],'legal_isolated_actions':result['same_public_input_isolated_actions_legal'],'new_BO3':0},flush=True)

if __name__=='__main__':main()
