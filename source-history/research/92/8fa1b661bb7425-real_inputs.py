"""Strict read-only production state and ordered complete original BO3 inputs."""
import json,time
from pathlib import Path
import runtime as r
def load(arm):
 import torch
 from ptcg_lab.tr16_source import read_full
 from ptcg_lab.tr17_policy_extensions import complete_sequences
 spec,source=r.input_source(arm)
 options={'reuse_validated':True} if r.VARIANT=='candidate' else {}
 value,point,mapping=read_full(source,source.name,spec['epoch'],spec['index_sha256'],**options)
 if point!=spec['index']['points'][-1]:raise ValueError('Frozen original source point changed')
 decisions=[];shards=[]
 for name,ref in sorted(mapping.items()):
  if not name.startswith('rollouts/'):continue
  r.guard();data=torch.load(source/ref['path'],map_location='cpu',weights_only=False)
  if data['policy_version']!=value['version']:continue
  if data['summary']['statuses']!=['DONE','DONE']:raise ValueError('Incomplete original BO3')
  decisions.extend(data['decisions']);shards.append((name,ref))
 if arm=='B':complete_sequences(decisions)
 if not decisions:raise ValueError('No original complete on-policy inputs')
 return spec,source,value,point,mapping,decisions,shards
def model(arm,variant,source,spec,value,device):
 from ptcg_lab.tr17_rl_core import load_full_actor,optimizer_for
 config=spec['config'];bundle=source/'control'/config['bundle_path']
 net,features,meta=load_full_actor(bundle,config['parent_model_sha256'],device,reset_value=False,model_extensions=config.get('model_extensions'))
 settings=config['ppo'];opt=optimizer_for(net,settings['actor_learning_rate'],settings['value_head_learning_rate'])
 net.load_state_dict(value['model']);opt.load_state_dict(value['optimizer'])
 if variant=='candidate':
  from ptcg_lab.tr17_candidate_switches import install_model,NAMES
  install_model(net,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
 return net,opt,features,meta
