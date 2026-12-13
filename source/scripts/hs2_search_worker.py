"""New common predictor/prior; original410-slot BO3 search comparisons."""
from pathlib import Path
import os,sys,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import torch
from ptcg_lab.io import read_json,atomic_json,sha256
from scripts.hs1_search_worker import profile,native


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);folder=ROOT/p['output_folder'];folder.mkdir(parents=True,exist_ok=True)
    assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv';torch.set_num_threads(1)
    for key in ('template','model_protocol'):assert sha256(ROOT/p[key]['path'])==p[key]['sha256']
    template=read_json(ROOT/p['template']['path'])
    for binding in (template['predictor'],template['prediction_admission']):assert sha256(ROOT/binding['path'])==binding['sha256']
    assert read_json(ROOT/template['prediction_admission']['path'])['prediction_admission_passed']
    result=profile(p,job,folder,template) if p['case']=='HS2_search_profile' else native(p,job,folder,template)
    result['case']=p['case'];result['HS2_shared_new_leaf_and_prior']=True
    atomic_json(folder/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in folder.rglob('*'):
            if file.is_file():archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
