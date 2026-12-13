import base64,copy,hashlib,json,unittest,zlib
from ptcg_lab.tr17_server_agent import pack_initialization,unpack_initialization,SOURCE_ENVELOPE_MAX,runtime_checker_hashes
from ptcg_lab.tr17_scope import validate_remote,AUTH,TARGET
from ptcg_lab.tr17_prepare import validate_training
from ptcg_lab.io import read_json

class NativeEnvelope(unittest.TestCase):
 def test_bounded_lossless_realistic_payload_and_corruption(self):
  value={'files':{'ptcg_lab/module.py':{'sha256':'a'*64,'base64':base64.b64encode(b'x'*1048600).decode()}},'keep':17}
  packed=pack_initialization(value)
  self.assertEqual(unpack_initialization(packed),value)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['sha256']='0'*64
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['base64']=base64.b64encode(zlib.compress(b'x'*(SOURCE_ENVELOPE_MAX+1))).decode()
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['base64']=base64.b64encode(base64.b64decode(corrupt['files_zlib']['base64'])+b'trailing').decode()
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
 def test_exact_checker_binding(self):
  raw=json.dumps({'runtime_sources':{'ptcg_lab/a.py':'a'*64}}).encode()
  manifest={'framework_v3_manifest_base64':base64.b64encode(raw).decode(),'framework_v3_manifest_sha256':hashlib.sha256(raw).hexdigest()}
  self.assertEqual(runtime_checker_hashes(manifest),{'ptcg_lab/a.py':'a'*64})
  manifest['framework_v3_manifest_sha256']='0'*64
  with self.assertRaises(ValueError):runtime_checker_hashes(manifest)
 def test_remote_arm_resources_and_target_are_not_relaxable(self):
  scope={'authorization':AUTH,'arm':'B','absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
    'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'execution_limit_seconds':3600}
  self.assertEqual(validate_remote(scope,'derived_scientific','TR17'),3600)
  for key,value in [('arm','C'),('absolute_unique_target',TARGET+1),('CPU_quota_cores',8),('maximum_reliable_commit_gap_seconds',900),('execution_limit_seconds',float('inf'))]:
   with self.subTest(key=key),self.assertRaises(ValueError):validate_remote(dict(scope,**{key:value}),'derived_scientific','TR17')
 def test_frozen_arm_configuration_including_B_schema(self):
  for arm in ('A','B'):
   config=read_json(f'research/autonomy/activations/TR17-full-scheme-AB-20261104/training-{arm}.json')
   validate_training(config,arm)
   for key,value in [('seed',10),('amp',True),('target_decisions',TARGET+1)]:
    with self.subTest(arm=arm,key=key),self.assertRaises(ValueError):validate_training(dict(config,**{key:value}),arm)
   config['ppo']['epochs']=3
   with self.assertRaises(ValueError):validate_training(config,arm)

if __name__=='__main__':unittest.main()
