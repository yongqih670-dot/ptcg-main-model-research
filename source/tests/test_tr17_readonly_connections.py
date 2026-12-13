import json,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from ptcg_lab.tr17_ssh_stream import open_readonly_stream

class ReadOnlyHandshakeRetries(unittest.TestCase):
 def execute(self,failures,detail='client_loop: send disconnect: Connection reset',code=255):
  calls=[]
  class Stream:
   def __init__(self,config,agent,error_log,deadline,**kwargs):
    self.index=len(calls);calls.append([]);self.process=SimpleNamespace(returncode=None);self.error_log=error_log
   def start_agent(self,path):calls[self.index].append('bootstrap')
   def request(self,operation,payload):
    calls[self.index].append(operation)
    if self.index<failures:
     with self.error_log.open('ab') as stream:stream.write(detail.encode())
     self.process.returncode=code;raise EOFError('simulated connection loss')
    return {'server_unix':payload['client_unix']} if operation=='clock' else {}
   def close(self):pass
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);package=root/'package';package.mkdir();output=root/'run';output.mkdir()
   for name in ('server_environment_agent.py','tr17_server_agent.py'):(package/name).write_bytes(b'pass\n')
   with patch('ptcg_lab.tr17_ssh_stream.SSHStream',Stream),patch('ptcg_lab.tr17_ssh_stream.time.sleep'):
    try:open_readonly_stream({},package,output,time.time()+600);success=True
    except EOFError:success=False
   records=json.loads((output/'training-connection-attempts.json').read_bytes())
  return success,calls,records
 def test_two_resets_then_success_never_initialize_or_start_a_job(self):
  success,calls,records=self.execute(2)
  self.assertTrue(success);self.assertEqual(len(calls),3)
  self.assertTrue(all(not row['job_initialize_sent'] for row in records))
  self.assertTrue(all(set(row)<={'bootstrap','load_base','clock'} for row in calls))
 def test_third_readonly_reset_stops_and_auth_or_code_errors_never_retry(self):
  success,calls,_=self.execute(3);self.assertFalse(success);self.assertEqual(len(calls),3)
  for detail,code in [('Permission denied (publickey)',255),('Connection reset',1)]:
   success,calls,_=self.execute(3,detail,code);self.assertFalse(success);self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
