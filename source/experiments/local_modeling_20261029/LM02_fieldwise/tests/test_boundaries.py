import copy,json,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'source'))
from lm.control import inside,authority,read,validate_ticket,ROOT as ACTIVE_ROOT


class BoundaryTests(unittest.TestCase):
    def test_only_explicit_TR12_closure_can_coexist_with_local_authority(self):
        original=read(ROOT/'authorization.json')
        main={'status':'stopped_by_user','current_phase':'TR12_EARLY_STOP_RECOVERY_AND_EVALUATION_COMPLETE','active_job':None,'current_user_pause':None}
        def values(path):
            if Path(path)==ROOT/'authorization.json':return original
            if Path(path)==ROOT/'state.json':return {'new_user_stop':False}
            if Path(path).name=='TR12_TRAINING_STOPPED_BY_USER.json':return {'training_stopped_by_user':True,'source_run_id':'20261028T120947Z_tr12-volume-segment-002-timed_f86562'}
            return main
        with patch('lm.control.read',side_effect=values):
            self.assertEqual(authority(),original)
            main['current_user_pause']={'requested':True}
            with self.assertRaises(RuntimeError):authority()
            main['current_user_pause']=None;main['current_phase']='USER_STOP_ALL_WORK'
            with self.assertRaises(RuntimeError):authority()

    def test_transient_atomic_replace_read_retried_but_persistent_denial_blocks(self):
        with patch('pathlib.Path.read_text',side_effect=[PermissionError('sharing'),'{"status":"ready"}']),patch('lm.control.time.sleep'):
            self.assertEqual(read('ignored'),{'status':'ready'})
        with patch('pathlib.Path.read_text',side_effect=PermissionError('persistent')),patch('lm.control.time.sleep'):
            with self.assertRaises(PermissionError):read('ignored')

    def test_TR12_ready_is_not_a_local_user_stop(self):
        original=read(ROOT/'authorization.json')
        def values(path):
            if Path(path)==ROOT/'authorization.json':return original
            if Path(path)==ROOT/'state.json':return {'new_user_stop':False}
            return {'status':'ready','current_user_pause':None}
        with patch('lm.control.read',side_effect=values):self.assertEqual(authority(),original)

    def test_paths_cannot_escape_or_traverse_parent(self):
        for name in ('../state.json','../../research/autonomy/state.json',str(ROOT.parents[1]/'research/autonomy/state.json')):
            with self.assertRaises(ValueError):inside(name)
        self.assertEqual(inside('tests/within.json'),ROOT/'tests/within.json')

    def test_wrong_authorization_scope_and_user_stop_fail_closed(self):
        original=read(ROOT/'authorization.json');state={'new_user_stop':False};main={'status':'running','current_user_pause':None}
        def values(path):
            if str(path).endswith('authorization.json'):return dict(original,scope_id='TR12')
            return state
        with patch('lm.control.read',side_effect=values):
            with self.assertRaises(ValueError):authority()
        def values(path):
            if Path(path)==ROOT/'authorization.json':return original
            if Path(path)==ROOT/'state.json':return {'new_user_stop':True}
            return main
        with patch('lm.control.read',side_effect=values):
            with self.assertRaises(RuntimeError):authority()
        def values(path):
            if Path(path)==ROOT/'authorization.json':return original
            if Path(path)==ROOT/'state.json':return state
            return {'status':'unknown','current_user_pause':None}
        with patch('lm.control.read',side_effect=values):
            with self.assertRaises(RuntimeError):authority()

    def test_incorrect_ticket_cannot_borrow_TR12_scope(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tests') as temp:
            p=Path(temp)/'ticket.json';p.write_text(json.dumps({'scope_id':'TR12','run_directory':str(ROOT/'runs/fake')}))
            with patch('lm.control.authority',return_value={}):
                with self.assertRaises(ValueError):validate_ticket(p)

    def test_wrong_source_or_checkpoint_ref_not_silently_repaired(self):
        from lm.control import sha
        a=read(ROOT/'authorization.json')
        self.assertEqual(sha(ROOT/'checkpoints/TR11_parent.pt'),a['parent_checkpoint_sha256'])
        self.assertFalse(a['TR12_budget_charge']);self.assertIsNone(a['cumulative_compute_caps'])
        self.assertLess(a['stop_new_unix'],a['deadline_unix'])


if __name__=='__main__':unittest.main()
