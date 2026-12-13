"""Collect immutable failed-run predictor endpoints without model updates."""
from pathlib import Path
import hashlib,json,os,signal,subprocess,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);source=Path(p['project_root'])/'jobs'/p['source_run']
    assert source.resolve()==source and source.stat().st_uid==os.getuid()==1005 and source!=job
    handle=p['source_handle']
    props=subprocess.run(['systemctl','--user','show',handle['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ExecMainExitTimestampMonotonic','-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10)
    props=dict(line.split('=',1) for line in props.stdout.splitlines() if '=' in line)
    assert props['InvocationID']==handle['invocation_id'] and props['ExecMainStartTimestampMonotonic']==handle['start_monotonic']
    assert props['ActiveState'] in ('failed','inactive') or props['SubState']=='exited'
    if props['ControlGroup']:
        cg=Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not cg.exists() or not (cg/'cgroup.procs').read_text().strip()
    progress=read_json(source/'progress.json');latest=progress['checkpoint_bundle'];assert latest==p['expected_latest_bundle']
    output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True);recovered=[]
    original_parameters=read_json(source/'parameters.json');original_prefix=original_parameters['output_folder']
    manifests=[]
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as result:
        for generation in (latest['generation']-1,latest['generation']):
            package=source/'prediction-checkpoints'/f'{generation:06}.zip'
            with zipfile.ZipFile(package) as archive:
                assert set(archive.namelist())=={'state.pt','descriptor.json'}
                descriptor=json.loads(archive.read('descriptor.json'));assert descriptor['generation']==generation
                assert descriptor['binding']==latest['descriptor']['binding']
                full=source/'prediction-checkpoints'/f'{generation:06}.pt'
                assert full.stat().st_size==descriptor['checkpoint_bytes'] and sha256(full)==descriptor['checkpoint_sha256']
                if generation==latest['generation']:assert sha256(package)==latest['sha256'] and descriptor==latest['descriptor']
                relative=(Path(p['output_folder'])/f'{generation:06}'/'state.pt').as_posix()
                result.write(full,relative);result.write(package,(Path(p['output_folder'])/f'{generation:06}'/'bundle.zip').as_posix())
                recovered.append({'generation':generation,'descriptor':descriptor,'full_state':{'path':relative,'sha256':sha256(full),'bytes':full.stat().st_size}})
        old=source/'control'/original_prefix;assert old.resolve().is_relative_to(source/'control') and not old.is_symlink()
        for file in sorted(old.rglob('*')):
            if not file.is_file():continue
            assert not file.is_symlink() and file.stat().st_uid==1005
            relative=(Path(original_prefix)/file.relative_to(old)).as_posix()
            result.write(file,relative);manifests.append({'path':relative,'sha256':sha256(file),'bytes':file.stat().st_size})
        metrics={'at':utcnow(),'case':'HS1_prediction_collect','complete':True,'source_run':p['source_run'],'source_terminal':props,
            'recovered_checkpoints':recovered,'original_output_files':manifests,'original_outputs_preserved':True,'model_or_optimizer_updates':0,
            'source_latest_optimizer_steps':latest['descriptor']['optimizer_steps'],'source_latest_epoch':latest['descriptor']['epoch']}
        atomic_json(output/'metrics.json',metrics);result.write(output/'metrics.json',(Path(p['output_folder'])/'metrics.json').as_posix())
    atomic_json(job/'metrics.json',metrics)


if __name__=='__main__':main()
