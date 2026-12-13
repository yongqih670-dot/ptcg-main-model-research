"""Load actual full actor dependencies on CPU before costly recovery reads."""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('candidate');r.live();r.guard()
from ptcg_lab.tr17_rl_core import load_full_actor
from ptcg_lab.tr17_candidate_switches import install_model,NAMES
rows=[]
for arm in ('A','B'):
 spec,source=r.input_source(arm);config=spec['config'];start=time.monotonic()
 net,features,meta=load_full_actor(source/'control'/config['bundle_path'],config['parent_model_sha256'],'cpu',reset_value=False,model_extensions=config.get('model_extensions'))
 install_model(net,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
 rows.append({'arm':arm,'meta':meta,'seconds':time.monotonic()-start,'source_public_catalog_hash':r.sha(r.ROOT/'candidate/ptcg_lab/public_cg/metadata.json')})
 del net,features
r.write_summary({'status':'PASS','full_real_model_dependency_closure':rows,'GPU_initialized':torch.cuda.is_initialized()})
