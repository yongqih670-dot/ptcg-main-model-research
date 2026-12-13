import base64
import copy
import hashlib
import unittest
from ptcg_lab.pb1_server_agent import pack_initialization, unpack_initialization


class MetadataCodec(unittest.TestCase):
    def fixture(self):
        raw=b'{"unchanged_manifest":'+b'"'+b'x'*1100000+b'"}'
        return {'files': {'ptcg_lab/fixture.py': {'base64': 'cGFzcw==', 'sha256': 'a'*64}},
                'manifest_base64': base64.b64encode(raw).decode(), 'manifest_sha256': hashlib.sha256(raw).hexdigest()}

    def test_large_original_manifest_roundtrips_without_new_wire_limit(self):
        original=self.fixture();packed=pack_initialization(original)
        self.assertEqual(unpack_initialization(packed),original)
        import json
        self.assertLess(len(json.dumps(packed).encode()),1024**2)

    def test_changed_hash_trailing_bytes_and_ambiguous_representation_rejected(self):
        packed=pack_initialization(self.fixture())
        for kind in ('hash','trailing','duplicate','decoded_bound'):
            bad=copy.deepcopy(packed)
            if kind=='hash':bad['manifest_xz']['sha256']='b'*64
            elif kind=='trailing':bad['manifest_xz']['base64']=base64.b64encode(base64.b64decode(bad['manifest_xz']['base64'])+b'junk').decode()
            elif kind=='duplicate':bad['manifest_base64']='e30='
            else:bad['manifest_xz']['raw_bytes']=4*1024**2+1
            with self.subTest(kind=kind),self.assertRaises(ValueError):unpack_initialization(bad)


if __name__=='__main__':unittest.main()
