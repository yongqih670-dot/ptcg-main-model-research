"""Align the curated checkout and local publication receipts to the verified commit."""
from pathlib import Path
import hashlib,json,subprocess,time
BASE=Path(__file__).resolve().parent
DEST=BASE/'curated-repository'
proof=json.loads((BASE/'tr12-publication-complete.local.json').read_text(encoding='utf-8'))
prepared=json.loads((BASE/'tr12-publication-prepared.local.json').read_text(encoding='utf-8'))
assert proof['status']=='complete' and proof['downloaded_all_curated_file_SHA256_verified']
assert proof['downloaded_tree_offline_checks']['verify_tr12_results.py']['verified_BO3']==5650
def git(*args):
    result=subprocess.run(['git','-c','safe.directory='+str(DEST).replace('\\','/'),
        '-c','credential.https://github.com.helper=',
        '-c','credential.https://github.com.helper=!gh auth git-credential',
        '-C',str(DEST),*args],capture_output=True,text=True,encoding='utf-8',timeout=120)
    if result.returncode:raise RuntimeError(result.stderr[:600])
    return result.stdout.strip()
assert git('rev-parse','HEAD')==proof['previous_commit']
assert git('write-tree')==proof['tree']
assert set(git('diff','--cached','--name-only').splitlines())==set(prepared['changed_paths'])
assert not git('diff','--name-only') and not git('ls-files','--others','--exclude-standard')
git('fetch','--no-tags','https://github.com/yongqih670-dot/ptcg-main-model-research.git',proof['commit'])
assert git('rev-parse',proof['commit']+'^{tree}')==proof['tree']
git('update-ref','refs/heads/main',proof['commit'],proof['previous_commit'])
assert not git('status','--porcelain')
assert git('rev-parse','HEAD')==proof['commit']
previous=json.loads((BASE/'PUBLICATION_CURRENT.json').read_text(encoding='utf-8'))
assert previous['remote_commit']==proof['previous_commit']
for name in ['PUBLICATION_CURRENT.json','SYNC_RECEIPT.json']:
    backup=BASE/'tr12-sync-before'/name
    assert not backup.exists()
    backup.write_bytes((BASE/name).read_bytes())
current=dict(previous)
current.update(status='TR12_final_selected_results_published_training_stopped',updated_unix=time.time(),
    previous_public_commit=proof['previous_commit'],remote_commit=proof['commit'],curated_files=proof['downloaded_source_files'],
    remote_verification_receipt='tr12-publication-complete.local.json',
    prior_curated_verification_receipt='curated-publication-complete.local.json',
    prior_publication_receipts='tr12-sync-before/',
    final_report_url=proof['repository']+'/blob/main/docs/TR12_FINAL_REPORT.md',
    README_url=proof['repository']+'/blob/main/README.md',
    pinned_download_url=proof['download_url'],
    downloaded_source_zip_bytes=proof['downloaded_source_zip_bytes'],
    downloaded_source_zip_sha256=proof['downloaded_source_zip_sha256'],
    TR12_final_evaluation_BO3=5650,TR12_conclusion='inconclusive',TR12_no_further_training=True,
    original_training_target_complete=False,original_authoritative_sources_unchanged=True,
    changed_public_files=proof['changed_public_files'],new_model_raw_or_recovery_payloads_uploaded=False)
for name in ['PUBLICATION_CURRENT.json','SYNC_RECEIPT.json']:
    (BASE/name).write_text(json.dumps(current,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for name,expected in prepared['source_preservation'].items():
    assert hashlib.sha256((BASE.parents[1]/name).read_bytes()).hexdigest()==expected
print(json.dumps({'commit':proof['commit'],'curated_checkout_clean':True,'publication_receipts_updated':True,
    'complete_original_data_retained':True,'full_data_upload_cancelled':True,'TR12_training_stopped':True}))
