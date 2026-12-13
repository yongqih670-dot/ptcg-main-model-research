"""Compare original and prospective logical census on the same owned roots."""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from dm3_common import AUTONOMY, GIB, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab import server_workspace as storage
from ptcg_lab.pf1_capacity_scan import scan_logical_bytes


REMOTE = r'''
from pathlib import Path
import base64
import hashlib
import json
import os
import shutil
import signal
import subprocess
import time

signal.alarm(100)
source=base64.b64decode(INPUT['source'],validate=True)
assert hashlib.sha256(source).hexdigest()==INPUT['sha256']
namespace={}
exec(compile(source,'owned_forward_census','exec'),namespace)
running=subprocess.check_output(['systemctl','--user','list-units','--all','--type=service','--state=running','--plain','--no-pager','--no-legend','ptcg-hybrid-*'],text=True,timeout=10)
assert not running.strip()
roots=[Path('/mnt/'+disk+'/project_user/ptcg-hybrid-v3') for disk in ('STORAGE4','STORAGE1','STORAGE2')]

def original(root):
    total=0
    for directory, dirs, names in os.walk(root,followlinks=False):
        for name in dirs+names:
            item=Path(directory)/name
            if item.is_symlink() or item.is_file():
                total+=item.lstat().st_size
    return total

observed=[]
for root in roots:
    assert root.resolve()==root and root.stat().st_uid==os.getuid() and not root.stat().st_mode & 0o077
    assert json.loads((root/'.ptcg-owner.json').read_text())=={'uid':os.getuid(),'root':str(root),'project_id':INPUT['project_id']}
    tick=time.monotonic(); old=original(root); old_time=time.monotonic()-tick
    tick=time.monotonic(); new=namespace['scan_logical_bytes'](root); new_time=time.monotonic()-tick
    assert old==new
    observed.append({'root':str(root),'original_bytes':old,'candidate_bytes':new,'original_seconds':old_time,'candidate_seconds':new_time})
print(json.dumps({'actual_same_roots':observed,'free_bytes':shutil.disk_usage(roots[0]).free,'owned_running_services':[]}))
'''


def check_headroom():
    with tempfile.TemporaryDirectory() as name:
        parent = Path(name)
        active, retained = parent/'active', parent/'retained'
        for folder in (active, retained):
            folder.mkdir()
            (folder/'fixture.bin').write_bytes(b'0123456789')
        profile = {'authority_canonical_sha256': 'dm3-capacity-fixture',
                   'retained_roots': [retained], 'project_id': 'dm3-fixture'}
        with (patch.object(storage, 'owned_root', return_value=retained),
              patch.object(storage, '_capacity_cache', {}),
              patch.object(storage.time, 'monotonic', side_effect=[100,102,146,147,149])):
            first=storage.observed_bytes(active,profile,completion_cache=True,dm3_census=True)
            held=storage.observed_bytes(active,profile,completion_cache=True,dm3_census=True)
            next_=storage.observed_bytes(active,profile,completion_cache=True,dm3_census=True)
        if first!=(20+(768+32)*2**20,10,False) or held!=(*first[:2],True) or next_!=first:
            raise ValueError('DM3 cache correlation, expiry, or combined growth margin differed')
        with (patch.object(storage,'observed_bytes',return_value=first),
              patch.object(storage.shutil,'disk_usage',return_value=type('Disk',(),{'free':20*GIB+500})())):
            passing=storage._admit_capacity(active,500,profile,first[0]+500,20*GIB,
                                             completion_cache=True,dm3_census=True)
            for growth,hard in ((501,first[0]+501),(500,first[0]+499)):
                try:
                    storage._admit_capacity(active,growth,profile,hard,20*GIB,completion_cache=True,dm3_census=True)
                except OSError:
                    pass
                else:
                    raise ValueError('Candidate weakened a hard physical or logical bound')
        if passing['conservative_growth_headroom_bytes']!=768*2**20 or scan_logical_bytes(active)!=10:
            raise ValueError('Candidate reported hard protection or actual census differs')


def main():
    began=time.monotonic()
    sys.path.insert(0,str(ROOT/'scripts'))
    from ac1_register import approved_ssh_command
    with exclusive(AUTONOMY/'hs4-controller.lock'):
        state=idle()
        phase=state['forward_phases'][KEY]
        check_headroom()
        config=load(verify(phase['latest_registered_config']))
        scan=ROOT/'ptcg_lab/pf1_capacity_scan.py'
        bound={'source':base64.b64encode(scan.read_bytes()).decode(),
               'sha256':ref(scan)['sha256'],'project_id':config['project_id']}
        command='INPUT = '+repr(bound)+'\n'+REMOTE
        run=subprocess.run(approved_ssh_command(config),input=command,text=True,capture_output=True,timeout=110,check=True)
        observed=json.loads(run.stdout)
        cost=time.monotonic()-began
        before=sum(x['original_seconds'] for x in observed['actual_same_roots'])
        after=sum(x['candidate_seconds'] for x in observed['actual_same_roots'])
        if len(observed['actual_same_roots'])!=3 or not 0<after<before or observed['free_bytes']<20*GIB:
            raise ValueError('The actual safe census needs exact equality and a measured runtime reduction')
        path=STAGE/'EQUIVALENT_CAPACITY_CENSUS_ACCEPTANCE.json'
        save(path,{'at':utcnow(),'complete':True,'actual':observed,'CPU_seconds':cost,'GPU_seconds':0,
                   'original_full_scan_seconds':before,'proposed_full_scan_seconds':after,
                   'cache_seconds_from_observation_completion':45,'conservative_growth_headroom_MiB':768,
                   'growth_charged_while_scanning_MiB_per_second':16,'independent_per_write_physical_floor_GiB':20,
                   'logical_charge_counts_hardlinks_per_path':True,'retained_roots_included':True,
                   'source':ref(scan),'capacity_admission':ref(ROOT/'ptcg_lab/server_workspace.py'),
                   'phase_training_updates':0})
        state['budget_used']['cpu_job_wall_hours']+=cost/3600
        phase.setdefault('support_CPU_receipts',[]).append(ref(path))
        publish(state,'Admit verified equivalent HDD4 census ahead of latest-state DM3 continuation.')
        print(ref(path),flush=True)


if __name__=='__main__':
    main()
