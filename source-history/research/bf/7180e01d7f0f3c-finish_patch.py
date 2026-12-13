from pathlib import Path
import json
root=Path(__file__).resolve().parent
report=root/'reports';report.mkdir(exist_ok=True)
(report/'PATCH_FAILURE_001.json').write_text(json.dumps({'status':'FAILED_STATIC_PATCH_COUNT_CHECK','expected_calls':4,'actual_calls':3,'command_exit_code':1,'observed_tool_wall_seconds':.5293669,'scientific_credit':0,'production_modified':False,'repair':'Correct exact occurrence count; continue only unexecuted final substitutions.'},indent=2))
p=root/'candidate/ptcg_lab/tr17_train.py';s=p.read_text()
old="transaction.next_batch(partial,settings['epochs'])";assert s.count(old)==3
s=s.replace(old,"transaction.next_batch(partial,settings['epochs'],sequence_cache)")
old="transaction.acknowledge(partial,chosen,metrics,settings['epochs'],inherited_pending)";assert s.count(old)==1
s=s.replace(old,"transaction.acknowledge(partial,chosen,metrics,settings['epochs'],inherited_pending,sequence_cache)")
p.write_text(s,encoding='utf-8')
