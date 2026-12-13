"""Authorize only a reconciled, zero-credit disposable engineering repeat."""
from dm5_build import *
from dm5_ppo_delta import train
rid='20261212T132436Z_dm5-engineering-06_8faa15'
with exclusive(LOCK):
    s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
    check(h['health_stop']==rid and h['by_branch']['eng']==[rid] and not h['scientific_training_admitted'],'specific failure only')
    f=ROOT/'runs'/rid;out=f/'remote-results'
    receipt=load(f/'ACCOUNTING.json');terminal=load(verify(receipt['terminal']))
    check(terminal['empty_cgroup'] and receipt['retained'] and receipt['branch']=='eng' and not receipt['accepted'],'disposable terminal')
    check(load(out/'DM4_RETAINED_ARCHIVE.json')['file_and_full_SHA256_verified'] and load(out/'DM4_CONFIG.json')['engineering_only'],'archive')
    check(load(out/'progress.json')['completed_updates']==0 and len(receipt['points'])==2 and all(x['unique']==x['complete_BO3']==0 and x['version']==110 for x in receipt['points']),'nonzero state')
    old=(f/'sources/dm4_fast_train.py').read_text('utf8')
    exact=old.replace('observed=time.time()-started>=900','window_elapsed=time.time()-started>=900').replace('if observed and (rate<150','if window_elapsed and (rate<150')
    new=train(source('fast_train'))
    check(new==exact and new!=old and "'bool' object has no attribute 'add'" in (f/'remote-stderr.log').read_text('utf8'),'only naming repair allowed')
    compile(new,'dm4_fast_train.py','exec')
    result=put(M/'ENGINEERING_RECOVERY_01.json',dict(at=utcnow(),failed=ref(f/'ACCOUNTING.json'),error=ref(f/'remote-stderr.log'),
        diagnosis='Engineering-only interval check reused the binding observation set name. First batch not committed, v110 and zero updates on both reliable points.',
        delta='Rename inherited elapsed-window Boolean in exactly two locations. No PPO, schedule, science or acceptance threshold changes.',
        previous=ref(f/'sources/dm4_fast_train.py'),expected_driver_sha=hashlib.sha256(new.encode()).hexdigest(),
        source=h['parent'],retained=ref(out/'DM4_RETAINED_ARCHIVE.json'),disposable_only=True,science_credit=0,repair=ref(Path(__file__))))
    h.setdefault('disposable_eng_repair',{})[rid]=result;del h['health_stop'];h['status']='engineering_ready'
    publish(s,'Redo disposable engineering from verified DM4 v110 only with the isolated instrumentation repair.')
    print(result)
