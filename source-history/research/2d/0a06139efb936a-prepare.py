from common import *
import ast
def main():
    base=R.parent/'v15_20261108_remaining_cpu_archive';candidate=OLD/'forward_candidate';copied={}
    for name in ['client.py','archive_protocol.py']:
        target=R/('accepted_client.py' if name=='client.py' else name);target.write_bytes((base/name).read_bytes());copied[name]=sha(target)
    # The tested full-hash/durable sink remains byte-for-byte unchanged.
    protocol=(R/'archive_protocol.py').read_text(encoding='utf-8').replace('SHARD_WORK_MAX=2**30','SHARD_WORK_MAX=128*2**20').replace('JOB_WHOLE_MAX=600','JOB_WHOLE_MAX=180')
    (R/'archive_protocol.py').write_text(protocol,encoding='utf-8')
    for name in ['window_sensor.py','sensor_reference.py','shared_gpu_policy.py','monitor_session.py','bounded_diagnostics.py','admission.py','test_window.py']:(R/name).write_bytes((candidate/name).read_bytes())
    audit=(R/'bounded_diagnostics.py').read_text(encoding='utf-8').replace('decoded_limit=128*2**20','decoded_limit=256*2**20')
    audit=audit.replace('self.query_count=0;self.all_query_children_reaped=True','self.query_count=0;self.all_query_children_reaped=True;self.maximum_query_record_bytes=0;self.maximum_inventory_record_bytes=0')
    audit=audit.replace("self.query_count+=1","self.query_count+=1;self.maximum_query_record_bytes=max(self.maximum_query_record_bytes,len(data))")
    audit=audit.replace('self._records.append((value,len(data)))',"if value.get('event')=='complete_inventory':self.maximum_inventory_record_bytes=max(self.maximum_inventory_record_bytes,len(data))\n        self._records.append((value,len(data)))")
    (R/'bounded_diagnostics.py').write_text(audit,encoding='utf-8')
    # Count TWO query records per slot (one timeout + one fresh inventory), plus
    # startup/exit and30% margin; decoded quota is distinct from bounded live RAM.
    admission=(R/'admission.py').read_text(encoding='utf-8').replace('*max_query_plus_inventory_record_bytes*1.3','*max_query_plus_inventory_record_bytes*2*1.3').replace('128*2**20','256*2**20')
    (R/'admission.py').write_text(admission,encoding='utf-8')
    save(R/'reports/SOURCE_ADOPTION.json',{'accepted_V15_copied_sha256':copied,'new_archive_shard_read_work_max_bytes':128*2**20,'new_archive_job_seconds_max':180,
      'new_decoded_quota_bytes':256*2**20,'diagnostic_RAM_and_physical_limits_unchanged':True,'forecast_two_attempts_per_slot_and30pct':True,
      'no_GPU_started':True,'original_V17_frozen_case_and_failure_unchanged':True})
if __name__=='__main__':main()
