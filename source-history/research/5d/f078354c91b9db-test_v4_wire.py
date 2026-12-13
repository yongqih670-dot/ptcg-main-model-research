import base64,hashlib,importlib.util,unittest,zlib
from pathlib import Path
spec=importlib.util.spec_from_file_location('wire_delta_inverse',Path(__file__).resolve().parents[1]/'delta_receiver.py');wire=importlib.util.module_from_spec(spec);spec.loader.exec_module(wire)
class OriginalWireIntegrity(unittest.TestCase):
 def test_shifted_original_roundtrip_and_corrupt_envelopes(self):
  import importlib
  from test_candidate import ROOT
  c=importlib.import_module('candidate.tr17_shift_codec')
  import numpy as np
  base=np.random.default_rng(19).integers(0,256,768*1024,dtype=np.uint8).tobytes();offset=128*1024;raw=base[offset+64:offset+64+256*1024]
  packed,offsets=c.encode(raw,base,0,offset,len(base));sha=hashlib.sha256(base).hexdigest();row=c.frame(raw,packed,offsets,offset,len(base),sha)
  self.assertLess(len(packed),len(raw)//10)
  self.assertEqual(zlib.decompress(base64.b64decode(wire.reconstruct(row,base,sha)['base64'])),raw)
  for bad in (dict(row,base_sha256='0'*64),dict(row,base_offsets=[-1]+offsets[1:]),dict(row,base_offsets=offsets[:-1]),dict(row,raw_bytes=2**20+1),dict(row,segment_bytes=1),dict(row,packed_sha256='0'*64),dict(row,base64='!')):
   with self.assertRaises(ValueError):wire.reconstruct(bad,base,sha)
  altered=bytearray(base);altered[offsets[0]]^=1
  with self.assertRaises(ValueError):wire.reconstruct(row,bytes(altered),sha)

 def test_shifted_foreign_alias_or_offset_rejected_before_base_read(self):
  import importlib
  from test_candidate import ROOT
  module=importlib.import_module('candidate.tr17_delta_receiver');sha='a'*64
  ack={'run_id':'owned','lease_epoch':1,'sequence':0,'commit_id':'c','bytes':16*2**20,'object':'objects/data-a','sha256':sha}
  row={'run_id':'owned','lease_epoch':1,'sequence':1,'bytes':16*2**20,'object':'objects/data-b'}
  frame={'codec':'zlib-xor-shift','base_sha256':sha,'base_run_id':'owned','base_epoch':1,'base_sequence':0,'base_ACK_commit_id':'c','base_bytes':16*2**20,'raw_bytes':65536,'offset':0,'segment_bytes':65536,'base_offsets':[0]}
  for changed,bad_ack in ((dict(frame,base_offsets=[-1]),ack),(frame,dict(ack,object='canonical/old.pt')),(frame,dict(ack,sha256='b'*64)),(dict(frame,base_epoch=2),ack)):
   with self.assertRaises(ValueError):module.inverse(changed,row,{sha:{'ack':bad_ack}}, {})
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
