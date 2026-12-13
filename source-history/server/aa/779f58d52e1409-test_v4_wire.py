import base64,hashlib,importlib.util,unittest,zlib
from pathlib import Path
spec=importlib.util.spec_from_file_location('wire_delta_inverse',Path(__file__).resolve().parents[1]/'delta_receiver.py');wire=importlib.util.module_from_spec(spec);spec.loader.exec_module(wire)
class OriginalWireIntegrity(unittest.TestCase):
 def test_inverse_rejects_missing_or_foreign_or_future_base_before_read(self):
  import importlib
  from test_candidate import ROOT
  module=importlib.import_module('candidate.tr17_delta_receiver')
  ack={'run_id':'owned','lease_epoch':1,'sequence':0,'commit_id':'c','bytes':20,'object':'objects/model-a'}
  result={'base_sha256':'a'*64,'base_run_id':'owned','base_epoch':1,'base_sequence':0,'base_ACK_commit_id':'c','base_bytes':20}
  row={'run_id':'owned','lease_epoch':1,'sequence':1,'bytes':20,'object':'objects/model-b'}
  for sources in (None,{'a'*64:Path('never-read')},{'a'*64:{'ack':dict(ack,lease_epoch=2)}},{'a'*64:{'ack':dict(ack,run_id='foreign')}},{'a'*64:{'ack':dict(ack,sequence=1)}}):
   with self.assertRaises(ValueError):module.inverse(result,row,sources,{})

 def test_lossless_original_and_corrupt_base_offset_packed_rejected(self):
  base=b'bound-original-state'*1000;actual=bytearray(base);actual[57]^=1;actual=bytes(actual);delta=bytes(a^b for a,b in zip(base,actual));packed=zlib.compress(delta,1);digest=hashlib.sha256(base).hexdigest()
  row={'base_sha256':digest,'base_bytes':len(base),'offset':0,'raw_bytes':len(actual),'raw_sha256':hashlib.sha256(actual).hexdigest(),'packed_sha256':hashlib.sha256(packed).hexdigest(),'base64':base64.b64encode(packed).decode(),'codec':'zlib-xor'}
  result=wire.reconstruct(row,base,digest);self.assertEqual(result['codec'],'zlib');self.assertEqual(zlib.decompress(base64.b64decode(result['base64'])),actual)
  for changed in [dict(row,base_sha256='0'*64),dict(row,offset=1),dict(row,raw_bytes=2**20+1),dict(row,packed_sha256='0'*64),dict(row,base64=base64.b64encode(packed[:-1]).decode(),packed_sha256=hashlib.sha256(packed[:-1]).hexdigest())]:
   with self.assertRaises(ValueError):wire.reconstruct(changed,base,digest)
  bad=bytearray(base);bad[51]^=2
  with self.assertRaises(ValueError):wire.reconstruct(row,bytes(bad),digest)
