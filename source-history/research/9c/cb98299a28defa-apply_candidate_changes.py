"""Apply exact reviewed edits only to this revision's isolated candidates."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def edit(name,old,new,count=1):
 p=ROOT/'candidate/ptcg_lab'/name;s=p.read_text('utf-8-sig')
 if s.count(old)!=count:raise ValueError('Source drift at '+name+': '+old[:80])
 p.write_text(s.replace(old,new),encoding='utf-8')
def main():
 edit('tr17_rl_core.py',"    rows=np.concatenate([s['rows'] for d in decisions for s in d['steps']])", "    layouts=getattr(model,'_candidate_batch_layouts',None)\n    plan=layouts.get(decisions,False) if layouts is not None else None\n    rows=np.concatenate([decisions[i]['steps'][j]['rows'] for i,j,_ in plan[1]]) if plan is not None else np.concatenate([s['rows'] for d in decisions for s in d['steps']])")
 edit('tr17_rl_core.py','    complete_sequences(decisions)\n    action_cache=',"    layouts=getattr(model,'_candidate_batch_layouts',None)\n    if layouts is None:complete_sequences(decisions)\n    else:layouts.get(decisions,True)\n    action_cache=")
 edit('tr17_transaction.py','def next_batch(value,epochs):','def next_batch(value,epochs,sequence_cache=None):')
 edit('tr17_transaction.py',"suffix=value['permutation'][value['offset']:];ends={group[-1] for group in value['game_groups']}","suffix=value['permutation'][value['offset']:];ends=sequence_cache.get(value['game_groups']) if sequence_cache is not None else {group[-1] for group in value['game_groups']}")
 edit('tr17_transaction.py','def acknowledge(value,chosen,metrics,epochs,inherited_count=0):','def acknowledge(value,chosen,metrics,epochs,inherited_count=0,sequence_cache=None):')
 edit('tr17_transaction.py',' expected=next_batch(value,epochs)',' expected=next_batch(value,epochs,sequence_cache)')
 edit('tr17_outbox.py',' def queue(self,relative,expected_sha256=None,*,_records=None):',' def queue(self,relative,expected_sha256=None,*,_records=None,_candidate_index=None):')
 edit('tr17_outbox.py',"  previous=next((r for r in rows if r['object']==relative),None)","  previous=_candidate_index.find(relative) if _candidate_index is not None else next((r for r in rows if r['object']==relative),None)")
 edit('tr17_outbox.py','  if _records is not None:_records.append(row)\n  return row','  if _records is not None:_records.append(row)\n  if _candidate_index is not None:_candidate_index.appended(row)\n  return row')
 edit('tr17_outbox.py',' def queue_recovery(self,commit,*,keepalive=None):\n  rows='," def queue_recovery(self,commit,*,keepalive=None):\n  if getattr(self,'_candidate_queue_index',False):\n   from .tr17_candidate_queue import queue_recovery\n   return queue_recovery(self,commit,keepalive)\n  rows=")
 edit('framework_v2_training.py',"        required = pending_digests(value['archive_state'])", "        candidate_pending = pending_digests(value['archive_state']) if getattr(self,'_candidate_reference_plan',False) else None\n        required = dict(candidate_pending) if candidate_pending is not None else pending_digests(value['archive_state'])")
 edit('framework_v2_training.py',"for name,digest in pending_digests(value['archive_state']).items()],", "for name,digest in (candidate_pending if candidate_pending is not None else pending_digests(value['archive_state'])).items()],")
 edit('training_control.py',"        paths=sorted(folder.glob('[0-9]'*6+'.json'))", "        index=getattr(self,'_candidate_event_index',None)\n        paths=index.paths(folder,'[0-9]'*6+'.json') if index is not None else sorted(folder.glob('[0-9]'*6+'.json'))")
 edit('tr17_train.py','    from .tr17_action_plan import configure as configure_action_plan\n    configure_action_plan(model,config)',"    from .tr17_candidate_switches import install_model,install_control\n    candidate_flags=install_model(model,config);install_control(control,candidate_flags)\n    from .tr17_candidate_layout import SequenceEnds\n    sequence_cache=SequenceEnds() if candidate_flags['sequence_index'] else None")
 edit('tr17_train.py',"    checkpoint_interval=profile['trigger_after_seconds']", "    backend._candidate_reference_plan=candidate_flags['checkpoint_reference_plan']\n    if outbox:outbox._candidate_queue_index=candidate_flags['outbox_index']\n    checkpoint_interval=profile['trigger_after_seconds']")
 edit('tr17_train.py',"transaction.next_batch(partial,settings['epochs'])", "transaction.next_batch(partial,settings['epochs'],sequence_cache)",3)
 edit('tr17_train.py',"transaction.acknowledge(partial,chosen,metrics,settings['epochs'],inherited_pending)","transaction.acknowledge(partial,chosen,metrics,settings['epochs'],inherited_pending,sequence_cache)")
 print('Candidate changes applied in isolated revision only')
if __name__=='__main__':main()
