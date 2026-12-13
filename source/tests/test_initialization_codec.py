import base64,copy,hashlib,json,unittest,zlib
from ptcg_lab.server_trial_agent import pack_initialization,unpack_initialization,SOURCE_ENVELOPE_MAX

class InitializationCodecTests(unittest.TestCase):
 def test_full_source_and_metadata_roundtrip_exact_before_original_checks(self):
  p={'operation':'initialize','sequence':8,'run_id':'same','manifest_base64':'unchanged',
   'files':{f'ptcg_lab/source{i}.py':{'base64':base64.b64encode((b'original source bytes\n'*1500)+bytes([i])).decode(),'sha256':str(i)} for i in range(20)}}
  packed=pack_initialization(p);self.assertLess(len(json.dumps(packed).encode()),SOURCE_ENVELOPE_MAX)
  self.assertEqual(unpack_initialization(packed),p);self.assertIn('files',p)
 def test_original_plain_protocol_stays_exact(self):
  p={'files':{'same':{}},'sequence':3};self.assertIs(unpack_initialization(p),p)
 def test_invalid_hash_truncation_and_trailing_stream_rejected(self):
  p=pack_initialization({'files':{'source':{'bytes':'original'}}})
  bad=copy.deepcopy(p);bad['files_zlib']['sha256']='0'*64
  with self.assertRaises(ValueError):unpack_initialization(bad)
  for change in [lambda b:b[:-2],lambda b:b+b'trailing',lambda b:b+zlib.compress(b'extra')]:
   bad=copy.deepcopy(p);bad['files_zlib']['base64']=base64.b64encode(change(base64.b64decode(bad['files_zlib']['base64']))).decode()
   with self.assertRaises(ValueError):unpack_initialization(bad)
 def test_expansion_bomb_and_declared_limit_rejected(self):
  raw=b'x'*(SOURCE_ENVELOPE_MAX+1)
  p={'files_zlib':{'schema':1,'raw_bytes':1,'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(zlib.compress(raw)).decode()}}
  with self.assertRaises(ValueError):unpack_initialization(p)
  p['files_zlib']['raw_bytes']=SOURCE_ENVELOPE_MAX+1
  with self.assertRaises(ValueError):unpack_initialization(p)
  with self.assertRaises(ValueError):pack_initialization({'files':{'source':'x'*SOURCE_ENVELOPE_MAX}})
 def test_ambiguous_or_wrong_source_map_rejected(self):
  p=pack_initialization({'files':{}});p['files']={}
  with self.assertRaises(ValueError):unpack_initialization(p)
  with self.assertRaises(ValueError):pack_initialization(p)
  raw=b'[]';p={'files_zlib':{'schema':1,'raw_bytes':2,'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(zlib.compress(raw)).decode()}}
  with self.assertRaises(ValueError):unpack_initialization(p)

if __name__=='__main__':unittest.main()
