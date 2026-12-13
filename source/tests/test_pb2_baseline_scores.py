import copy,unittest
from scripts.pb2_baseline_scores import merge
from scripts.pb2_final_scores import normalize


class CorrectedScoresTests(unittest.TestCase):
    def setUp(self):
        self.plan={'cells':[{'cell_id':'parent__opp','candidate_id':'parent','opponent_id':'opp','series_count':2}],
            'policies':{'parent':{'model_sha256':'original-model'}}}
        self.rows=[{'series_id':i,'candidate_id':'parent','opponent_id':'opp','cell_id':'parent__opp','candidate_seat':i%2,
            'frozen_model_sha256':'original-model','result':'error' if i==0 else 'loss','policy_invalid_count':int(i==0),
            'statuses':['ERROR','DONE'] if i==0 else ['DONE','DONE']} for i in range(2)]
        self.original=normalize(self.rows,self.plan)
        self.slots=[{k:v for k,v in self.rows[0].items() if k in ['series_id','candidate_id','opponent_id','cell_id','candidate_seat']}]
        self.slots[0]['original_error_row']={'path':'old/0.json','sha256':'old-error'}
        self.new=copy.deepcopy(self.rows[0]);self.new.update(result='win',policy_invalid_count=0,statuses=['DONE','DONE'])

    def test_only_frozen_error_is_corrected_original_is_unchanged(self):
        before=copy.deepcopy(self.original);result,provenance=merge(self.original,[self.new],self.plan,self.slots)
        self.assertEqual(self.original,before);self.assertEqual(result[1],before[1]);self.assertEqual(result[0]['score'],1.)
        self.assertEqual(provenance[0]['original_error_row']['sha256'],'old-error')

    def test_successful_slot_cannot_be_replaced(self):
        wrong=copy.deepcopy(self.new);wrong.update(series_id=1,candidate_seat=1)
        with self.assertRaises(AssertionError):merge(self.original,[wrong],self.plan,self.slots)

    def test_model_identity_cannot_change(self):
        self.new['frozen_model_sha256']='other-model'
        with self.assertRaises(AssertionError):merge(self.original,[self.new],self.plan,self.slots)

    def test_new_error_is_retained_and_not_converted_to_success(self):
        result,_=merge(self.original,[self.rows[0]],self.plan,self.slots)
        self.assertEqual(result[0]['result'],'error');self.assertEqual(result[0]['score'],0.)


if __name__=='__main__':unittest.main()
