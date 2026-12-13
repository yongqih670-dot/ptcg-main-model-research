"""Inert hash-only mixed-input cache prototype; never supplies recovery state."""


def PB1_completion_reserve_seconds(manifest,training):
    # The registered small native cut retains a six-minute segment closing
    # reserve, plus its unchanged >=240s native checkpoint estimate. The real
    # zero case measured105s for two cold restores and the failed empty cut.
    # Scientific BC/PPO and all other engineering cases retain their600s.
    if (manifest.get('new_diagnostic_identity')=='PB1' and manifest.get('engineering_only') is True
            and manifest.get('PB1_engineering_case') in ('cut','check_cut')
            and training.get('PB1_arm') in ('C','D')):
        return 360
    return 600


def missing_cached_input_uploads(project,files,spec):
    from pathlib import Path
    from ptcg_lab.io import read_json,sha256
    project=Path(project).resolve()
    run=spec['run_id']
    if not isinstance(run,str) or not run or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in run):
        raise ValueError('Immutable input capsule run escaped the project')
    path=project/'runs'/run/'remote-training-manifest.json'
    if path.is_symlink() or not path.resolve().is_relative_to(project) or sha256(path)!=spec['manifest_sha256']:
        raise ValueError('Original immutable input capsule manifest changed')
    old=read_json(path)
    if old.get('new_diagnostic_identity')!='PB1':raise ValueError('PB1 cannot borrow another phase input capsule')
    sizes={}
    for row in old['file_map']:
        if row['sha256'] in sizes and sizes[row['sha256']]!=row['bytes']:
            raise ValueError('Conflicting immutable cached input lengths')
        sizes[row['sha256']]=row['bytes']
    result=[]
    for row in files:
        if row['sha256'] in sizes:
            if sizes[row['sha256']]!=row['bytes']:raise ValueError('Cached input declared size differs')
        else:result.append(row)
    return result


def materialize_PB1_cached_inputs(root,job,manifest):
    import os
    from pathlib import Path
    from ptcg_lab.io import read_json,sha256
    from ptcg_lab.server_workspace import inside
    from ptcg_lab.pb1_scope import validate_remote
    validate_remote(manifest['TR13_runtime_scope'],manifest['mode'],manifest['new_diagnostic_identity'])
    if manifest['new_diagnostic_identity']!='PB1' or not manifest.get('input_capsule'):
        raise ValueError('Only independently admitted PB1 immutable inputs may use this cache')
    root=Path(root);job=Path(job)
    sources=[job];spec=manifest['input_capsule'];seen={job.name};capsule=None
    while spec:
        run=spec['run_id']
        if (not isinstance(run,str) or not run or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in run)
                or run in seen or len(sources)>4):
            raise ValueError('Input capsule ancestry cycle, path or original bounded depth differs')
        seen.add(run)
        source=inside(root,root/'jobs'/run)
        if sha256(source/'training-manifest.raw.json')!=spec['manifest_sha256']:
            raise ValueError('Hash-bound immutable input capsule manifest changed')
        bound=read_json(source/'training-manifest.raw.json')
        if bound.get('new_diagnostic_identity')!='PB1':
            raise ValueError('Mixed input reuse cannot borrow an unrelated phase capsule')
        sources.append(source)
        if capsule is None:capsule=source
        spec=bound.get('input_capsule')
    # Every file is independently checked before any hard link is installed.
    # Search current uploaded blobs first, then each pinned input ancestor.
    # A nearer corrupt blob is an error; never silently hide corruption.
    pending=[]
    for item in manifest['file_map']:
        source=None
        for folder in sources:
            candidate=inside(root,folder/'stage'/(item['sha256']+'.blob'))
            if candidate.exists():
                source=candidate;break
        if source is None or source.stat().st_size!=item['bytes'] or sha256(source)!=item['sha256']:
            raise ValueError('Immutable cached or newly uploaded training input changed/missing')
        target=inside(root,job/'control'/item['path'])
        if target.exists():raise ValueError('Input materialization cannot replace a reviewed source')
        pending.append((source,target))
    for source,target in pending:
        target.parent.mkdir(parents=True,exist_ok=True)
        os.link(source,target)
    return manifest,capsule
