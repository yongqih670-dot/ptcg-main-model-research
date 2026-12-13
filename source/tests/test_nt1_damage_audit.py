import unittest
from ptcg_lab.nt1_damage_audit import PublicDamageAudit
from tests.test_nt1_tactics import fixture

class DamageTrace(unittest.TestCase):
 def start(self):
  obs,tr=fixture();obs['current']['round']=1;a=PublicDamageAudit();a.expect(obs,tr,[0]);return a,obs
 def test_native_overkill_log_and_HP_clamp_are_reported_explicitly(self):
  for damage in [-180,-100]:
   a,obs=self.start();obs['logs']=[{'type':15,'serial':1,'attackId':120},{'type':16,'serial':2,'value':damage,'putDamageCounter':False}];a.observe(obs)
   report=a.result();self.assertEqual(report['covered_attack_ids'],[120]);self.assertEqual(report['mismatches'],0);self.assertEqual(report['native_records'],1)
 def test_disagreement_is_not_silently_masked(self):
  a,obs=self.start();obs['logs']=[{'type':15,'serial':1,'attackId':120},{'type':16,'serial':2,'value':-30,'putDamageCounter':False}];a.observe(obs)
  self.assertEqual(a.result()['mismatches'],1)
 def test_unresolved_events_not_counted_as_success(self):
  a,obs=self.start();obs['current']['round']=2;a.observe(obs);report=a.result()
  self.assertEqual(report['native_records'],0);self.assertTrue(report['unresolved_excluded_from_error_denominator'])
 def test_damage_counters_and_unrelated_attack_HP_logs_are_ignored(self):
  a,obs=self.start();obs['logs']=[{'type':16,'serial':2,'value':-30,'putDamageCounter':False}];a.observe(obs)
  self.assertEqual(a.result()['native_records'],0)

if __name__=='__main__':unittest.main()
