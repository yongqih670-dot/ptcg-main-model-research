"""New branch-specific identity and observability checks. No learning equation changes."""
from dm5_remote import replace

def sampler(t):
    t=replace(t,"        rows.append({'series_id':series,", """        if protocol.get('engineering_probe'):
            offset=series-3670
            if offset<len(fixed):index=1+len(history)+offset
            elif offset==len(fixed):index=0
            elif offset==len(fixed)+1:index=1
        spec=choices[index]
        if index<=len(history):
            # DM4 history descriptors retain DM2's unused files map. Bind actual historical bytes instead.
            spec={**spec,'files':{'model.pt':spec['model_sha256'],'deck.csv':sha256(Path(snapshot).parent/'deck.csv')}}
        rows.append({'slot':'latest_self' if index==0 else 'history_self' if index<=len(history) else 'fixed',
                     'series_id':series,""")
    t=replace(t,"'opponent':choices[index]","'opponent':spec")
    t=replace(t,"    row.pop('sample_observations', None)", """    if (row['opponent_identity']['id']!=spec['id'] or row['opponent_identity']['model_sha256']!=spec['model_sha256']
        or other.invalid or any(v.get('random_fallback_calls') for v in row['opponent_diagnostics'])):
        raise ValueError('Fixed opponent identity, validity or fallback')
    row.update(slot=task['slot'],series_uid=[w['branch'],task['series_id']])
    row.pop('sample_observations', None)""")
    t=replace(t,"            model = deepcopy(actor)", """            if sha256(source)!=spec['model_sha256']:raise ValueError('Changed snapshot before load')
            model = deepcopy(actor)""")
    return t

def checkpoint(t):
    t=replace(t,"        self.rows.append(row)", """        r=row['summary']
        if r['branch']!=self.config['dm5_branch'] or r['series_uid']!=[r['branch'],r['series_id']]:
            raise ValueError('Cross branch rollout')
        if self.rows and (self.rows[-1]['summary']['series_id']+1!=r['series_id']
                        or self.rows[-1]['summary']['policy_version']!=r['policy_version']):
            raise ValueError('Duplicate BO3 or mixed versions')
        self.rows.append(row)""")
    t=replace(t,"record={'kind':'rollout','first':previous","record={'kind':'rollout','branch':state['branch'],'learner_version':state['version'],'first':previous")
    t=replace(t,"        state['pending_objects'].append(record)", """        if end+1!=state['cursor'] or len(self.rows)!=end-previous+1 or self.rows[-1]['summary']['policy_version']!=str(state['version']):
            raise ValueError('Uncommitted, duplicate or wrong-version tail')
        state['pending_objects'].append(record)""")
    t=replace(t,"            if len(records)!=entry['BO3']:", """            if (entry['branch']!=state['branch'] or entry['learner_version']!=state['version']
               or any(row['summary']['branch']!=state['branch'] or row['summary']['policy_version']!=str(state['version']) for row in records)):
                raise ValueError('Stale rollout')
            if len(records)!=entry['BO3']:""")
    t=replace(t,"        return decisions", """        start=state['updates'][-1]['until_cursor'] if state['updates'] else 3670
        if (recorded_series!=list(range(start,state['cursor'])) or state['cursor']-3670!=state['complete_BO3']
                or any(d['decision_namespace']!='DM5/'+state['branch'] for d in decisions)):
            raise ValueError('Checkpoint gap or branch identity mismatch')
        return decisions""")
    return t

FINAL=r"""
def final_cold(config):
    import sys
    from .framework_v2_training import semantic_digest
    from .ppo_accounting import update_decisions
    root=owned_root(config['root'],config['project_id']);job=inside(root,config['job'])
    control=inside(job,config['control'])
    if (job.name!=config['run_id'] or control!=Path(__file__).resolve().parents[1] or config['job_kind']!='PPO'
        or config['engineering_only'] or torch.cuda.device_count()!=1):
        raise ValueError('Cold validation requires the same owned GPU service')
    guard=ResourceGuard(config)
    strict_cuda();torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction((guard.decision['GPU_budget_MiB']-512)*2**20/torch.cuda.get_device_properties(0).total_memory)
    branch=config['dm5_branch'];index=read_json(job/'DM4_OBJECT_INDEX.json');points=index['recovery_points']
    if len(points)!=2 or max(index['reliable_checkpoint_gaps_seconds'])>800:raise ValueError('Cold recovery point cadence')
    model,features=load_actor(control/config['bundle_path'],config['parent_model_sha256'],config['model_extensions'],'cuda')
    settings=config['protocol']['PPO_settings']
    optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
    semantics=[]
    for point in points:
        value=load_checkpoint(job,point)
        if value['run_id']!=job.name or value['configuration_sha256']!=config['plan_sha256']:raise ValueError('Cold identity')
        restore(model,optimizer,value)
        state=value['state']
        rng=np.random.default_rng()
        rng.bit_generator.state=state['sample_rng']
        if (state['branch']!=branch or state['protocol_signature']!=config['protocol_signature']
            or semantic_digest(rng.bit_generator.state)!=semantic_digest(state['sample_rng'])
            or semantic_digest(state['legacy_sampler_rng'])!=config['parent_sampler']['legacy_sampler_rng']):
            raise ValueError('Cold RNG or league change')
        semantics.append(value['semantic_sha256'])
    if (state['unique']<700000 or state['complete_BO3']<3000 or state['cursor']!=3670+state['complete_BO3']
        or state['partial'] is not None or state['pending_objects'] or state['gpu_behavior_logp'] is not None
        or state['version']!=110+len(state['updates']) or len(state['updates'])!=len(state['model_health'])
        or len(state['history'])!=91+len(state['updates'])):raise ValueError('Cold endpoint conditions')
    verify_models(control,config,state)
    position=3670;credit=0
    for version,(u,health) in enumerate(zip(state['updates'],state['model_health'],strict=True),111):
        if credit>=700000 and position-3670>=3000:raise ValueError('Beyond first qualifying update')
        if u['start_cursor']!=position or u['version']!=version or u['branch']!=branch or u['until_cursor']<=position:
            raise ValueError('Chronology of PPO updates changed')
        position=u['until_cursor'];credit+=update_decisions(u)
        if (health['total_DM5_unique']!=credit or health['total_DM5_BO3']!=position-3670
                or u['sampler_learner']['first_batch_ratio_max_abs']>1e-6):
            raise ValueError('PPO coverage verification')
    if position!=state['cursor'] or credit!=state['unique']:raise ValueError('Stage counters')
    history=[]
    for i,row in enumerate(state['history']):
        if row['version']!=i+20 or i>=91 and not row['actor']['id'].startswith('DM5-'+branch+'-self-'):
            raise ValueError('Foreign history')
        if i%8==0:guard.check(4)
        entry=row['model']
        sem=semantic_digest(torch.load(verified(job,entry),weights_only=True,map_location='cpu'))
        if i<91 and (sem!=config['history_semantics'][i] or dict(kind='snapshot',**entry)!=config['initial_snapshots'][i]):
            raise ValueError('Parent history mutated')
        history.append({'version':i+20,'semantic':sem,'sha256':entry['sha256']})
    endpoint=next(x for x in index['objects'] if x['kind']=='scientific_endpoint')
    final=semantic_digest(torch.load(verified(job,endpoint),weights_only=True,map_location='cpu'))
    if final!=history[-1]['semantic'] or final!=semantic_digest(model.state_dict()):raise ValueError('Cold export changed')
    atomic_json(job/'DM5_FINAL_COLD.json',dict(passed=True,branch=branch,run=job.name,parent_run=config['science_parent_run'],
        checkpoint=points[-1],points=points,full_semantics=semantics,history=history,first_joint_threshold_verified=True,
        complete_BO3=position-3670,unique=credit,all_model_Adam_rng_sampler_exact=True,new_optimizer_steps=0,
        at=utcnow(),fresh_process=True,model_semantic=final,identity=state['protocol_signature']))

"""
def science(t):
    t=replace(t,"'entropy','value_loss','grad_norm'", "'entropy','policy_loss','value_loss','grad_norm'")
    t=replace(t,"'total_DM4_","'total_DM5_")
    t=replace(t,"    return {**means,'version':row['version']", """    import copy
    return {**means,'branch':state['branch'],'series_start':row['start_cursor'],'cursor':row['until_cursor'],
            'new_BO3':row['until_cursor']-row['start_cursor'],'at':row['at'],'minibatch':row['minibatch'],
            'decision_identity':row['decision_digest'],'positive_exposures':actual_exposures,'skip_count':len(row['steps'])-len(successful),
            'max_attempted_KL':max(item['approx_kl'] for item in row['steps']),
            'cumulative_seats':copy.deepcopy(state['seat_counts']),'version':row['version']""")
    t=replace(t,"    if resume:\n        journal.entries.extend", """    from .framework_v2_training import semantic_digest
    if (state['branch']!=config['dm5_branch'] or state['protocol_signature']!=config['protocol_signature']
        or state['lineage']['source']!=config['science_parent_run'] or state['cursor']!=3670+state['complete_BO3']
        or len(state['history'])!=91+len(state['updates']) or state['version']!=110+len(state['updates'])
        or state['unique']!=sum(u['unique_PPO_trained_decisions'] for u in state['updates'])
        or semantic_digest(sample_rng.bit_generator.state)!=semantic_digest(state['sample_rng'])):raise ValueError('Restart identity')
    if resume:
        if (value['run_id']!=resume['source'] or value['configuration_sha256']!=config['plan_sha256']
            or config['inherited_objects']!=[{'kind':'snapshot',**x['model']} for x in state['history']]+state['pending_objects']):
            raise ValueError('Unaccepted branch source')
        journal.entries.extend""")
    t=replace(t,"        journal.entries.append({'kind':'snapshot',**state['history'][-1]['model']})\n    journal.save","        journal.entries.extend(config['initial_snapshots'])\n    journal.save")
    t=replace(t,"'pending_shards':len(state['pending_objects'])", """'pending_shards':len(state['pending_objects']),
                'branch':state['branch'],'unique':state['unique'],'complete_BO3':state['complete_BO3'],'version':state['version'],
                'source':state['lineage'],'original_semantics':state['restored_parent_state_semantic_sha256'],
                'history_count':len(state['history']),'sampler':semantic_digest(state['sample_rng']),
                'partial_steps':state['partial']['positive_optimizer_steps'] if state['partial'] else 0""")
    t=replace(t,"                        journal.observe(material)", """                        key=row['slot'] if row['slot']!='fixed' else row['opponent']
                        unit=state['seat_counts'].setdefault(key,[[0,0,0],[0,0,0]])[row['learner_seat']]
                        unit[0 if reward>0 else 1 if reward<0 else 2]+=1
                        journal.observe(material)""")
    t=replace(t,"                health=summarized_update(row,state,timing)", """                timing['durable_total']=journal.durable_seconds
                timing['shared_wait_observed']=guard.shared_wait_seconds
                timing['segment_wall']=time.time()-config['started_unix']
                health=summarized_update(row,state,timing)
                health['run_id']=config['run_id']
                prev_row=state['model_health'][-1] if state['model_health'] else {}
                same=prev_row.get('run_id')==config['run_id']
                last=prev_row['segment_phase_seconds'] if same else {}
                elapsed=timing['segment_wall']-last.get('segment_wall',0)
                elapsed-=timing['shared_wait_observed']-last.get('shared_wait_observed',0)
                health['segment_includes_resumed_exposure']=bool(resume and not same)
                health['segment_update_seconds']=elapsed
                health['BO3_per_hour']=health['new_BO3']*3600/elapsed
                health['unique_per_hour']=health['new_effective_unique']*3600/elapsed""")
    t=replace(t,"    output={'at':utcnow(),'status':reason", """    output={'branch':state['branch'],'lineage':state['lineage'],'minibatch_reductions':state['minibatch_reductions'],
            'durable_seconds':journal.durable_seconds,'timing':dict(timing),'seat_counts':state['seat_counts'],
            'GPU_peak_bytes':torch.cuda.max_memory_allocated(),'at':utcnow(),'status':reason""")
    t=replace(t,"    atomic_json(job/'DM4_PPO_RESULT.json',output)", """    atomic_json(job/'DM4_PPO_RESULT.json',output)
    if finished:
        import sys,gc
        del features,model,optimizer
        gc.collect();torch.cuda.empty_cache()
        subprocess.run([sys.executable,'-B','-m','ptcg_lab.dm4_science_ppo','--cold','--config',config['path']],
                    cwd=control,timeout=max(1,config['deadline_unix']-time.time()-60),check=True)
        if not read_json(job/'DM5_FINAL_COLD.json')['passed']:raise RuntimeError('Final cold verification failed')""")
    t=replace(t,"if __name__=='__main__':",FINAL+"\nif __name__=='__main__':")
    t=replace(t,"    run(read_json(parser.parse_args().config))","""    parser.add_argument('--cold',action='store_true')
    args=parser.parse_args()
    (final_cold if args.cold else run)(read_json(args.config))""")
    return t
