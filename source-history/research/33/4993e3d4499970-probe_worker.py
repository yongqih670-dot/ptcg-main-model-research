"""One real full-size B model/game numerical and cost pilot, zero science."""
import argparse,copy,json,os,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
p=argparse.ArgumentParser();p.add_argument('variant',choices=['baseline','candidate']);args=p.parse_args()
began=time.monotonic();torch=r.bind(args.variant);r.guard();r.live()
import real_inputs
from ptcg_lab import tr17_rl_core as core,tr17_transaction as tx
from ptcg_lab.tr17_policy_extensions import complete_sequences
from ptcg_lab.tr17_gpu_checks import before_optimizer,audit_bptt,cpu
from ptcg_lab.framework_v2_training import semantic_digest
spec,source,value,point,mapping,ds,shards=real_inputs.load('B')
net,opt,features,meta=real_inputs.model('B',args.variant,source,spec,value,'cuda')
torch.cuda.set_per_process_memory_fraction(10*2**30/torch.cuda.get_device_properties(0).total_memory)
groups=complete_sequences(ds);chosen=groups[0];fixture=[ds[i] for i in chosen]
out=r.ROOT/('pilot-'+args.variant);out.mkdir();core.restore_rng(value['rng'])
t=time.monotonic();parity=before_optimizer(net,fixture,features.b.STOP,out,value['version']);parity_s=time.monotonic()-t
r.guard();t=time.monotonic();audit_bptt(net,fixture,features,out);bptt_s=time.monotonic()-t
settings=spec['config']['ppo'];adv,ret=core.gae(ds,settings['gamma'],settings['gae_lambda']);adv=(adv-adv.mean())/(adv.std()+1e-8)
core.restore_rng(value['rng']);cursor=tx.begin(ds,adv,ret,settings['minibatch_initial']);ids=tx.next_batch(cursor,settings['epochs']);r.guard()
t=time.monotonic();metrics=core.ppo_step(net,opt,[ds[i] for i in ids],adv[ids],ret[ids],features.b.STOP,clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],max_grad_norm=settings['max_grad_norm'],target_kl=settings['target_kl'],normalize_advantages=False)
tx.acknowledge(cursor,ids,metrics,settings['epochs'],len(ds));torch.cuda.synchronize();step_s=time.monotonic()-t
result={'model':cpu(net.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(core.rng_state()),'partial':cursor,'metrics':metrics}
torch.save(result,out/'actual-next-step.pt')
parameters=list(net.base.named_parameters());plan=getattr(net.base,'_candidate_reference_parameter_names',None)
counts={'all_bytes_per_core':sum(p.numel()*p.element_size() for _,p in parameters),'selected_bytes_per_core':sum(p.numel()*p.element_size() for name,p in parameters if plan is None or name in plan[1])}
r.write_summary({'status':'PASS','variant':args.variant,'source_version':value['version'],'original_pending_decisions':len(ds),'full_game_parity':parity,'parity_seconds':parity_s,'BPTT_seconds':bptt_s,'real_PPO_batch_decisions':len(ids),'real_PPO_step_seconds':step_s,'step_metrics':metrics,'actual_complete_games_in_batch':len(complete_sequences([ds[i] for i in ids])),'parameter_transfer':counts,'GPU_max_bytes':torch.cuda.max_memory_allocated(),'total_seconds':time.monotonic()-began,'state_file_sha256':r.sha(out/'actual-next-step.pt'),'original_source_untouched':True,'is_formal_eight_case_performance':False})
