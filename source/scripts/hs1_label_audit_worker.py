"""Stream one official BO3 at a time into separate public inputs/private labels."""
from pathlib import Path
import gzip,hashlib,json,os,sys,time,zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.hs1_replay_labels import extract_aligned,SCHEMA
from ptcg_lab.hand_belief import HandBelief,target_supported


def proposal_audit(examples,decks):
    beliefs=[HandBelief(decks),HandBelief(decks)]
    counts={'eligible':0,'compatible':0,'actual_hand_supported':0,'unknown_hand':0}
    for actor,target in examples:
        belief=beliefs[actor['seat']];obs=actor['observation'];belief.update(obs)
        if not actor['train_eligible']:continue
        counts['eligible']+=1
        proposal=belief.proposal(obs,actor['own_deck'])
        if proposal is None:continue
        counts['compatible']+=1
        counts['actual_hand_supported']+=int(target_supported(proposal,target['opponent_hand']))
        counts['unknown_hand']+=int(proposal['sizes'][2]>0)
    return counts


def write_gzip(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as raw:
        with gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=1,mtime=0) as stream:
            for row in rows:stream.write((json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False)+'\n').encode())
        raw.flush();os.fsync(raw.fileno())
    return {'path':path.relative_to(ROOT).as_posix(),'bytes':path.stat().st_size,'sha256':sha256(path)}


def main():
    p=read_json(sys.argv[1]);job=Path(p['job']);assert os.environ['CUDA_VISIBLE_DEVICES']=='' and sys.prefix==p['project_root']+'/.venv'
    binding=p['pilot'];path=ROOT/binding['path'];assert sha256(path)==binding['sha256'];pilot=read_json(path)
    decks=None
    if p.get('training_deck_prior'):
        ref=p['training_deck_prior'];assert sha256(ROOT/ref['path'])==ref['sha256']
        decks=[row['cards'] for row in read_json(ROOT/ref['path'])['decks']]
    output=ROOT/p['output_folder'];output.mkdir(parents=True,exist_ok=True);index=output/'index.json';rows=read_json(index)['sources'] if index.exists() else []
    done={v['episode_id'] for v in rows};target={v['episode_id'] for v in pilot['episodes']};assert done<=target
    def report():
        aligned=[v for v in rows if v['status']=='aligned'];result={'at':utcnow(),'case':'HS1_label_audit','complete':len(rows)==len(target),
            'pilot':binding,'requested_BO3':len(target),'processed_BO3':len(rows),'aligned_BO3':len(aligned),'rejected_BO3':len(rows)-len(aligned),
            'aligned_decisions':sum(v['summary']['aligned_decisions'] for v in aligned),
            'training_frames':sum(v['summary']['training_frames'] for v in aligned),
            'alignment_admission_passed':len(rows)==len(target) and len(aligned)>=p['minimum_aligned_BO3'],
            'model_or_optimizer_steps':0,'real_PPO_decision_credit':0,'schema':SCHEMA}
        if decks is not None:
            result['proposal_audit']={key:sum(v['proposal_audit'][key] for v in aligned)
                for key in ('eligible','compatible','actual_hand_supported','unknown_hand')}
        atomic_json(index,{'schema':SCHEMA,'pilot':binding,'sources':rows});atomic_json(job/'progress.json',result)
        return result
    report()
    for source in pilot['episodes']:
        if source['episode_id'] in done:continue
        if time.time()>p['work_deadline_unix']-60:break
        row={'episode_id':source['episode_id'],'partition':source['partition'],'source':source}
        try:
            path=ROOT/source['path'];assert sha256(path)==source['compressed_sha256']
            with gzip.open(path,'rb') as stream:raw=stream.read()
            if hashlib.sha256(raw).hexdigest()!=source['source_raw_sha256']:raise ValueError('Original official raw bytes differ')
            episode=json.loads(raw);del raw
            examples,summary=extract_aligned(episode,source['episode_id']);del episode
            if decks is not None:row['proposal_audit']=proposal_audit(examples,decks)
            public=output/'public'/f"{source['episode_id']}.jsonl.gz";targets=output/'targets'/f"{source['episode_id']}.jsonl.gz"
            row.update(status='aligned',summary=summary,public=write_gzip(public,(a for a,t in examples)),
                targets=write_gzip(targets,(t for a,t in examples)));del examples
        except Exception as exc:
            row.update(status='rejected',reason=type(exc).__name__+': '+str(exc)[:600],original_source_preserved=True)
        rows.append(row);done.add(source['episode_id']);report()
        # Immutable per-BO3 reconstruction points. No optimizer state exists yet.
        checkpoints=output/'data-checkpoints';checkpoints.mkdir(exist_ok=True)
        atomic_json(checkpoints/f'{len(rows):04}.json',{'schema':SCHEMA,'completed_episode_ids':sorted(done),'index_sha256':sha256(index),'source_capsule_bound':binding})
    result=report();atomic_json(output/'metrics.json',result);atomic_json(job/'metrics.json',result)
    with zipfile.ZipFile(job/'artifacts.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for file in output.rglob('*'):
            if file.is_file():archive.write(file,file.relative_to(ROOT).as_posix())


if __name__=='__main__':main()
