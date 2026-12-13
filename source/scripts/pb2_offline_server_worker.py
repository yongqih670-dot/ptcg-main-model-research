"""Reuse the original public teacher audit/objective on server CPU, with fixed models."""
from pathlib import Path
import json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from scripts import pb2_offline_test_core as core

def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sys.prefix==p['project_root']+'/.venv'
    os.environ['PTCG_JOB_DEADLINE_UNIX']=str(p['work_deadline_unix'])
    config=p['offline_config'];ph,models=core.verify_models(ROOT,config)
    protocol=core.checked(ROOT,ph['main_science_protocol']);output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True)
    original_atomic=core.atomic_json
    def publish(path,value):
        original_atomic(path,value)
        if Path(path).name=='progress.json':original_atomic(job/'progress.json',value)
    core.atomic_json=publish
    atomic_json(job/'progress.json',{'at':utcnow(),'stage':p['case'],'model_or_optimizer_steps':0})
    try:
        if p['case']=='offline_audit':result=core.acquire(ROOT,config,output,ph,models,protocol)
        else:
            index=core.checked(ROOT,config['PB2_offline_test_index'])
            if any(group['games'] for group in index['groups']):result=core.teacher(ROOT,config,output,ph,models,protocol)
            else:result={'at':utcnow(),'complete':True,'eligible_complete_BO3':0,'summaries':{},
                'all500_source_outcomes':index['all500_source_outcomes'],
                'classification':'no_eligible_teacher_sources_no_teacher_fit_conclusion','no_source_replacement':True}
    except TimeoutError:
        if p['case']!='offline_teacher':raise
        result={'at':utcnow(),'complete':False,'bounded_normal_teacher_segment':True,
           'completed_BO3_role_statistics_preserved':True,'no_new_sources_models_or_optimizer_steps':True}
    result.update(case=p['case'],four_fixed_models=config['PB2_four_fixed_models'],server_CPU_only=True,
       model_or_optimizer_steps=0)
    atomic_json(output/'metrics.json',result);atomic_json(job/'metrics.json',result)
    atomic_json(job/'progress.json',{'at':utcnow(),'stage':p['case'],'complete':result['complete']})
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for f in output.rglob('*'):
            if f.is_file():z.write(f,f.relative_to(ROOT).as_posix())

if __name__=='__main__':main()
