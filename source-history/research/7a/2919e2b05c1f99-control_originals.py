"""Shared exact original verifier. Manifest/ACK identity is explicit when bound."""
from bounded_cpu_client import verify_original,proof_size
IDENTITY=('run_id','lease_epoch','sequence','object','sha256','bytes','archive_relative','storage','schema_version','commit_id')
def verify_catalog_original(proof,reference,expected_ACK=None):
 if proof_size(proof)!=reference['bytes']:raise ValueError('Manifest/original size mismatch')
 if proof['kind']=='original_full_hash_ACK':
  ack=proof['ACK']
  if ack['sha256']!=reference['sha256'] or ack['bytes']!=reference['bytes']:raise ValueError('Manifest/ACK hash or size mismatch')
  if expected_ACK is not None and any(ack.get(k)!=expected_ACK.get(k) for k in IDENTITY):raise ValueError('Frozen ACK identity mismatch')
  if 'path' in reference and expected_ACK is not None and ack['object']!=reference['path']:raise ValueError('Manifest/ACK object identity mismatch')
 verify_original(proof,reference['sha256'])
 return {'sha256':reference['sha256'],'bytes':reference['bytes'],'full_original_verify_called':True,'verifier':'bounded_cpu_client.verify_original'}
