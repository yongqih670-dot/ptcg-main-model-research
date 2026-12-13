"""Finite project-owned migration endpoint; no shell actions or foreign writes."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

OLD='/srv/storage1/project_user/ptcg-hybrid-v3';NEW='/srv/storage2/project_user/ptcg-hybrid-v3'
PROJECT='00000000-0000-0000-0000-4000ec5b6d9f'
session=None


def operate(p):
    global session
    root=Path(NEW);source=Path(OLD);uid=os.getuid()
    if uid!=1005:raise ValueError('Unexpected server UID')
    if p['operation']=='initialize':
        if session is not None:raise RuntimeError('Migration session already initialized')
        rid=p['run_id']
        if not re.fullmatch(r'[A-Za-z0-9_-]{12,100}',rid):raise ValueError('Invalid run identity')
        parent=root.parent
        if (parent.is_symlink() or parent.resolve()!=parent or parent.stat().st_uid!=uid
                or not os.access(parent,os.W_OK|os.X_OK) or root.exists()):
            raise ValueError('Migration requires the absent target beneath owned real parent')
        if abs(time.time()-p['client_unix'])>5:raise ValueError('Server clock differs')
        if not 120<p['deadline_unix']-time.time()<=7200:raise ValueError('Migration deadline differs')
        if shutil.disk_usage(parent).free<40*2**30:raise OSError('Insufficient target reserve')
        manager_env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
        units=subprocess.run(['systemctl','--user','list-units','ptcg-hybrid-*','--all','--no-legend','--no-pager'],
            capture_output=True,text=True,check=True,timeout=10,env=manager_env).stdout
        if units.strip():raise RuntimeError('Existing project unit must be reconciled before migration')
        root.mkdir(mode=0o700)
        owner={'project_id':PROJECT,'uid':uid,'root':NEW}
        def write(path,obj):
            with path.open('x',encoding='utf-8') as f:json.dump(obj,f);f.flush();os.fsync(f.fileno())
        write(root/'.ptcg-owner.json',owner)
        for name in ['jobs','tmp','migration-control']: (root/name).mkdir(mode=0o700)
        control=root/'migration-control'/rid;control.mkdir(mode=0o700);(control/'ptcg_lab').mkdir(mode=0o700)
        allowed={'ptcg_lab/'+x for x in ['__init__.py','io.py','systemd_job.py','resource_profile.py','storage_profile.py','server_workspace.py','storage_copy_worker.py']}|{'migration_worker.py'}
        if set(p['files'])!=allowed:raise ValueError('Unexpected migration code closure')
        for relative,item in p['files'].items():
            data=base64.b64decode(item['base64'],validate=True)
            if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Staged source digest differs')
            with (control/relative).open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        sys.path.insert(0,str(control))
        from ptcg_lab.storage_profile import validate
        from ptcg_lab.server_workspace import owned_root,admit
        from ptcg_lab.resource_profile import verify_actual_machine
        validate(p['storage_profile'],root);owned_root(source,PROJECT);write(root/'.ptcg-storage.json',p['storage_profile'])
        machine=verify_actual_machine(p['server_resource_profile']);capacity=admit(root,20*2**30)
        job=root/'jobs'/rid;job.mkdir(mode=0o700)
        ticket={'kind':'storage_migration','mode':'cold_copy','run_id':rid,'lease_epoch':p['lease_epoch'],
            'project_id':PROJECT,'project_root':NEW,'source_root':OLD,'unit':p['unit'],
            'job_directory':str(job),'ticket_path':str(job/'ticket.json'),'control_root':str(control),
            'deadline_unix':p['deadline_unix'],'memory_max_bytes':p['server_resource_profile']['memory_max_bytes'],
            'cpu_quota_cores':p['server_resource_profile']['cpu_quota_cores'],'server_resource_profile':p['server_resource_profile'],
            'workspace_hard_max_bytes':50*2**30,'storage_profile':p['storage_profile'],'stop_grace_seconds':45,
            'io_bytes_per_second':p['io_bytes_per_second']}
        write(job/'ticket.json',ticket);session={'ticket':ticket,'job':job}
        return {'ticket':ticket,'machine':machine,'capacity':capacity,'parent_dev':parent.stat().st_dev,
            'target_dev':root.stat().st_dev,'source_dev':source.stat().st_dev,'target_uid':root.stat().st_uid,
            'target_realpath':str(root.resolve()),'target_mode':oct(root.stat().st_mode&0o777)}
    if session is None:raise RuntimeError('Migration session not initialized')
    from ptcg_lab.systemd_job import start_verified,inspect_service,identity,stop_verified,terminal
    from ptcg_lab.io import atomic_json,sha256
    job=session['job'];ticket=session['ticket'];boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if p['operation']=='start':
        if 'identity' in session:raise RuntimeError('Same job cannot be launched twice')
        handle,properties=start_verified(ticket);session['identity']=handle;atomic_json(job/'identity.json',handle)
        return {'identity':handle,'service_properties':properties,'host_boot_id':boot,'server_unix':time.time()}
    handle=session['identity'];properties=inspect_service(ticket['unit'])
    if properties.get('LoadState')!='loaded' or identity(properties,boot)!=handle:raise RuntimeError('Migration invocation differs')
    if p['operation']=='stop':properties=stop_verified(handle)
    if p['operation'] in ('status','stop'):
        result={'identity':handle,'service_properties':properties,'host_boot_id':boot,'server_unix':time.time(),
            'terminal':terminal(properties)}
        for name in ['copy-progress.json','copy-failure.json','actual-resource-limits.json']:
            if (job/name).exists():result[name]=json.loads((job/name).read_text())
        if result['terminal']:
            cg=properties.get('ControlGroup','')
            if cg:
                path=Path('/sys/fs/cgroup')/cg.lstrip('/')/'cgroup.procs'
                if path.exists() and path.read_text().strip():raise RuntimeError('Terminal copy cgroup still populated')
        return result
    if p['operation']=='evidence':
        if not terminal(properties):raise RuntimeError('Evidence read requires terminal copy')
        if p['name'] not in ['full-copy-manifest.json.gz','actual-resource-limits.json','copy-progress.json','stdout.log','stderr.log','copy-failure.json']:
            raise ValueError('Unexpected evidence file')
        path=job/p['name'];offset=p.get('offset',0);size=p.get('size',512*1024)
        if type(offset) is not int or offset<0 or type(size) is not int or not 0<size<=512*1024:raise ValueError('Invalid evidence chunk')
        if not path.exists():return {'absent':True}
        with path.open('rb') as f:f.seek(offset);data=f.read(size)
        return {'name':path.name,'bytes':path.stat().st_size,'offset':offset,'base64':base64.b64encode(data).decode(),
            'file_sha256':sha256(path),'chunk_sha256':hashlib.sha256(data).hexdigest()}
    raise ValueError('Unknown migration operation')


for line in sys.stdin.buffer:
    p=json.loads(line)
    try:result={'sequence':p['sequence'],'ok':True,'result':operate(p)}
    except BaseException as exc:result={'sequence':p['sequence'],'ok':False,'error':type(exc).__name__+': '+str(exc)}
    print(json.dumps(result,separators=(',',':')),flush=True)
