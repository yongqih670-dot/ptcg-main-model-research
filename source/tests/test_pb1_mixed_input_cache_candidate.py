"""Actual file materialization, corruption and ancestor coverage checks."""
from pathlib import Path
import hashlib
import tempfile
import unittest
from ptcg_lab.io import atomic_json,read_json,sha256
from scripts.pb1_mixed_input_cache_candidate import materialize_PB1_cached_inputs,missing_cached_input_uploads,PB1_completion_reserve_seconds


class MixedInputs(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.old=self.root/'jobs/old';self.job=self.root/'jobs/new'
        for folder in (self.old,self.job):(folder/'stage').mkdir(parents=True)
        original=Path(__file__).resolve().parents[1]/'runs/20261110T054609Z_pb1-C-native-PPO-001_da6179/remote-training-manifest.json'
        actual=read_json(original)
        self.manifest={k:actual[k] for k in ('TR13_runtime_scope','mode','new_diagnostic_identity')}
        self.a=self.blob(self.old,b'unchanged-frozen-policy','agents/policy/model.pt')
        self.c=self.blob(self.job,b'new-independent-zero-PPO-D-fork','inputs/PB1-fork.pt')
        self.old_manifest={'new_diagnostic_identity':'PB1','file_map':[self.a],'files':[]}
        atomic_json(self.old/'training-manifest.raw.json',self.old_manifest)
        self.manifest.update(input_capsule={'run_id':'old','manifest_sha256':sha256(self.old/'training-manifest.raw.json')},
                             file_map=[self.a,self.c],files=[{'sha256':self.c['sha256'],'bytes':self.c['bytes']}])

    def blob(self,folder,data,path):
        digest=hashlib.sha256(data).hexdigest();(folder/'stage'/(digest+'.blob')).write_bytes(data)
        return {'path':path,'sha256':digest,'bytes':len(data)}

    def test_actual_new_fork_and_exact_cached_policy_are_both_materialized(self):
        actual,capsule=materialize_PB1_cached_inputs(self.root,self.job,self.manifest)
        self.assertIs(actual,self.manifest);self.assertEqual(capsule,self.old)
        for row in self.manifest['file_map']:
            self.assertEqual(sha256(self.job/'control'/row['path']),row['sha256'])

    def test_nearest_new_or_old_corruption_cannot_be_hidden_by_another_copy(self):
        for folder,row in [(self.job,self.c),(self.old,self.a)]:
            path=folder/'stage'/(row['sha256']+'.blob');original=path.read_bytes();path.write_bytes(original+b'bad')
            with self.assertRaisesRegex(ValueError,'changed/missing'):
                materialize_PB1_cached_inputs(self.root,self.job,self.manifest)
            self.assertFalse((self.job/'control').exists())
            path.write_bytes(original)

    def test_scientific_job_can_find_the_fresh_D_fork_in_nearest_ancestor(self):
        middle=self.root/'jobs/middle';(middle/'stage').mkdir(parents=True)
        fork=self.job/'stage'/(self.c['sha256']+'.blob')
        (middle/'stage'/fork.name).write_bytes(fork.read_bytes());fork.unlink()
        bound={**self.manifest,'new_diagnostic_identity':'PB1'}
        atomic_json(middle/'training-manifest.raw.json',bound)
        self.manifest['input_capsule']={'run_id':'middle','manifest_sha256':sha256(middle/'training-manifest.raw.json')}
        materialize_PB1_cached_inputs(self.root,self.job,self.manifest)
        self.assertEqual(sha256(self.job/'control'/self.c['path']),self.c['sha256'])

    def test_manifest_tamper_or_unknown_phase_rejected(self):
        self.manifest['input_capsule']['manifest_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'manifest'):
            materialize_PB1_cached_inputs(self.root,self.job,self.manifest)
        self.manifest['input_capsule']['manifest_sha256']=sha256(self.old/'training-manifest.raw.json')
        self.manifest['new_diagnostic_identity']='NT1'
        with self.assertRaises(ValueError):materialize_PB1_cached_inputs(self.root,self.job,self.manifest)

    def test_only_the_new_independent_fork_needs_upload_with_full_current_file_map(self):
        local=self.root/'runs/old';local.mkdir(parents=True)
        (local/'remote-training-manifest.json').write_bytes((self.old/'training-manifest.raw.json').read_bytes())
        files=[{'sha256':r['sha256'],'bytes':r['bytes'],'file':r['sha256']+'.blob'} for r in (self.a,self.c)]
        needed=missing_cached_input_uploads(self.root,files,self.manifest['input_capsule'])
        self.assertEqual(needed,[files[1]])
        self.assertEqual(self.manifest['file_map'],[self.a,self.c])

    def test_a_different_model_hash_cannot_be_substituted_by_cached_bytes(self):
        local=self.root/'runs/old';local.mkdir(parents=True)
        (local/'remote-training-manifest.json').write_bytes((self.old/'training-manifest.raw.json').read_bytes())
        files=[{'sha256':self.a['sha256'],'bytes':self.a['bytes']+1}]
        with self.assertRaisesRegex(ValueError,'size'):
            missing_cached_input_uploads(self.root,files,self.manifest['input_capsule'])

    def test_only_explicit_disposable_native_PPO_cuts_get_the_measured_closing_reserve(self):
        manifest={'new_diagnostic_identity':'PB1','engineering_only':True,'PB1_engineering_case':'cut'}
        self.assertEqual(PB1_completion_reserve_seconds(manifest,{'PB1_arm':'C'}),360)
        self.assertEqual(PB1_completion_reserve_seconds(manifest,{'PB1_arm':'D'}),360)
        for change in [{'engineering_only':False},{'new_diagnostic_identity':'TR17'},{'PB1_engineering_case':'collect'}]:
            self.assertEqual(PB1_completion_reserve_seconds({**manifest,**change},{'PB1_arm':'C'}),600)
        for role in ['BC','OPPONENT_BC']:
            self.assertEqual(PB1_completion_reserve_seconds(manifest,{'PB1_arm':role}),600)


if __name__=='__main__':unittest.main()
