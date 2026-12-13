"""Real public-input zero-equivalence and matched immutable head origins."""
from pathlib import Path
import base64,copy,gzip,json,os,random,sys,time,uuid
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import numpy as np
import torch
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.pf1_policy import fresh_head,optimizer_for,projections
from ptcg_lab.pf1_features import PredictionFeatures,EXTRAS
from ptcg_lab.tr17_rl_core import choose_decision
from ptcg_lab.token_features import forced_selection
from ptcg_lab.agents import validate_action
from pb2_remote_transport import bounded_rpc,render
BASE=ROOT/'research/autonomy/activations/PF1-prediction-input-20261118'

def ref(p):return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}

def main():
    began=time.monotonic();rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_pf1-cpu-origin_'+uuid.uuid4().hex[:6];run=ROOT/'runs'/rid;run.mkdir();sp=ROOT/'research/autonomy/state.json';s=read_json(sp);h=s['forward_phases']['PF1'];assert not s['active_run_id'] and not (ROOT/'research/autonomy/job.lock').exists()
    h['engineering_run_ids'].append(rid);s.update(active_run_id=rid,active_job={'run_id':rid,'pid':os.getpid(),'compute_kind':'cpu','limit_seconds':1800});atomic_json(sp,s);atomic_json(run/'config.json',{'at':utcnow(),'phase':'PF1','role':'engineering','authority':h['authority'],'limit_seconds':1800,'scientific_credit':0})
    code=1
    try:
        torch.set_num_threads(1);protocol=read_json(ROOT/h['protocol']['path']);old=read_json(ROOT/'research/autonomy/state.json')['forward_phases']['HS2'];index=read_json(ROOT/old['complete_data_index']['path']);row=next(v for v in index['sources'] if v['partition']=='train' and v['status']=='aligned');binding=row['public']
        response=bounded_rpc(read_json(ROOT/'configs/pb2-opponent-bc-science-012.json'),render("import pathlib,hashlib,json,base64;root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');p=root/REF['path'];raw=p.read_bytes();assert len(raw)==REF['bytes'] and hashlib.sha256(raw).hexdigest()==REF['sha256'];print(json.dumps({'bytes':base64.b64encode(raw).decode()}))",REF=binding),run,time.time()+1700,60,True)
        public=BASE/'CPU-public-training-fixture.jsonl.gz';public.write_bytes(base64.b64decode(response['bytes']));assert sha256(public)==binding['sha256']
        features={arm:PredictionFeatures(ROOT,protocol,arm) for arm in ('S3','S4')};width=features['S3'].prediction_width;heads={arm:fresh_head(arm,width) for arm in ('S3','S4')}
        assert semantic_digest(heads['S3'].state_dict())==semantic_digest(heads['S4'].state_dict())
        fixed=BASE/'FIXED_PROJECTIONS.pt';atomic_torch_save(fixed,{'state':features['S3'].state_projection,'candidate':features['S3'].action_projection},replace=False)
        frames=[]
        with gzip.open(public,'rt',encoding='utf-8') as stream:
            for line in stream:
                actor=json.loads(line)
                if actor['train_eligible']:frames.append(actor)
                if len(frames)>=32:break
        trackers={};processed=0;nonzero=0;cached=[]
        for actor in frames:
            obs=actor['observation'];seat=actor['seat'];key=(seat,obs['current']['round'])
            for arm,f in features.items():
                if (arm,key) not in trackers:trackers[(arm,key)]=f.Tracker(actor['own_deck'])
                trackers[(arm,key)].update(obs)
            if forced_selection(obs['select']):continue
            actions={}
            for arm,f in features.items():
                tracker=trackers[(arm,key)]
                action,decision=choose_decision(heads[arm],f,obs,tracker,0,greedy=True);validate_action(obs,action);actions[arm]=action
                for step in decision['steps']:
                    compact=torch.from_numpy(step['rows']);scores,values,_=heads[arm].forward_step(compact)
                    assert torch.equal(scores,compact[:,1:1+f.b.MAX_OPTIONS]) and torch.equal(values,compact[:,:1])
                    cached.append(step['rows'])
                nonzero+=int(np.count_nonzero(tracker._pf1_prediction)>0) if arm=='S4' else 0
            assert actions['S3']==actions['S4'];processed+=1
        assert processed>=8 and nonzero>0
        # A disposable two-step gradient/cold check cannot alter either saved
        # scientific zero-origin or any frozen D/predictor parameter.
        clone=copy.deepcopy(heads['S4']);opt=optimizer_for(clone);x=torch.from_numpy(np.concatenate(cached[-2:]))
        old=semantic_digest(clone.state_dict());losses=[]
        for _ in range(2):
            logits,values,_=clone.forward_step(x);loss=logits[:,0].mean()+values.square().mean();opt.zero_grad();loss.backward();opt.step();losses.append(float(loss.detach()))
        assert semantic_digest(clone.state_dict())!=old
        for f in features.values():assert all(not p.requires_grad and p.grad is None for p in f.parent.parameters()) and all(not p.requires_grad and p.grad is None for p in f.predictor.model.parameters())
        origins={}
        for arm,head in heads.items():
            random.seed(2026111805);np.random.seed(2026111805);torch.manual_seed(2026111805);optimizer=optimizer_for(head)
            origin={'schema':'PF1_complete_origin_v1','arm':arm,'model':head.state_dict(),'optimizer':optimizer.state_dict(),'RNG':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},'CPU_sampler_RNG':torch.get_rng_state(),'state':{'version':0,'model_revision':0,'optimizer_steps':0,'effective_unique':0,'cursor':0,'pending':[],'partial_PPO':None,'updates':[]},'binding':h['protocol'],'D_model':protocol['D_model'],'predictor':protocol['predictor'],'projections':ref(fixed),'GPU_RNG_initialization_seed':2026111805}
            path=BASE/(arm+'-initial-complete-state.pt');atomic_torch_save(path,origin,replace=False);restored=torch.load(path,map_location='cpu',weights_only=False);assert semantic_digest(restored)==semantic_digest(origin);origins[arm]={**ref(path),'bytes':path.stat().st_size}
        schema={'at':utcnow(),'version':'PF1-public-prediction-features-v1','card_ids':features['S3'].cards,'extras':list(EXTRAS),'prediction_width':width,'compact_row_width':heads['S3'].width,'frozen_D_width':features['S3'].parent.base.d,'context_projection':64,'candidate_projection':32,'fixed_projections':ref(fixed),'zero_padding_for_invalid_options':True,'turn0_predictor_unavailable':'All new channels zero; original D still runs','S3_masks_all_new_channels_including_availability':True,'critic_predictor_channels':False,'no_native_search_or_true_opponent_hand_or_prize_input':True,'new_trainable_parameters_each':sum(p.numel() for p in heads['S3'].parameters()),'cached_frozen_readouts_exact':'Frozen D/GRU parameters never optimize; current on-policy readouts are valid stop-gradient inputs for PPO replay; complete games remain required'}
        atomic_json(BASE/'FEATURE_SCHEMA_FROZEN.json',schema)
        result={'at':utcnow(),'complete':True,'accepted':True,'real_public_training_episode_id':row['episode_id'],'public_fixture':ref(public),'actual_nonforced_public_decisions':processed,'original_D_logits_and_values_exact_at_zero':True,'both_arm_initial_actions_equal':True,'S4_prediction_nonzero_public_frames':nonzero,'matched_initial_parameters_exact':True,'frozen_D_and_predictor_gradients_absent':True,'CPU_disposable_two_optimizer_steps_only':True,'scientific_optimizer_steps':0,'origins':origins,'feature_schema':ref(BASE/'FEATURE_SCHEMA_FROZEN.json'),'GPU_native_difference_still_required':True}
        atomic_json(run/'metrics.json',result);atomic_json(BASE/'CPU_INITIALIZATION_ACCEPTED.json',{**result,'run_id':rid});s=read_json(sp);h=s['forward_phases']['PF1'];h.update(initial_CPU_origins=origins,feature_schema=ref(BASE/'FEATURE_SCHEMA_FROZEN.json'),CPU_initialization=ref(BASE/'CPU_INITIALIZATION_ACCEPTED.json'));atomic_json(sp,s);code=0;print(json.dumps({'run_id':rid,'accepted':True,'real_public_decisions':processed,'new_trainable_parameters':schema['new_trainable_parameters_each'],'compact_row_width':schema['compact_row_width'],'next':'One real both-arm native/GPU/optimizer/cold difference, then original fixed science'}),flush=True)
    finally:
        elapsed=time.monotonic()-began;atomic_json(run/'attempts.json',[{'attempt':1,'seconds':elapsed,'counted_execution_seconds':elapsed,'exit_code':code,'result':'completed' if code==0 else 'failed','engineering_only':True}]);s=read_json(sp);h=s['forward_phases']['PF1'];h['CPU_seconds_charged']+=elapsed;s['budget_used']['cpu_job_wall_hours']+=elapsed/3600;s.update(active_run_id=None,active_job=None,updated_at=utcnow());atomic_json(sp,s);latest=read_json(ROOT/'research/autonomy/latest-continuation.json');latest.update(at=utcnow(),PF1=h,active_run_id=None,active_job_identity=None,budget_snapshot=s['budget_used']);atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)

if __name__=='__main__':main()
