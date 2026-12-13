"""Read one public server episode for schema validation; never select a model."""
import argparse
from collections import Counter
import json
from pathlib import Path
from datetime import datetime, timezone
from kaggle.api.kaggle_api_extended import KaggleApi


def episode_record(episode):
    return {'id':episode.id,'create_time':episode.create_time.isoformat() if episode.create_time else None,
            'end_time':episode.end_time.isoformat() if episode.end_time else None,
            'state':episode.state.name,'type':episode.type.name,
            'agents':[{'submission_id':a.submission_id,'index':a.index,'reward':a.reward,
                       'state':a.state.name,'team_id':a.team_id} for a in episode.agents]}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--submission-id',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    api=KaggleApi();api.authenticate()
    episodes=[episode_record(e) for e in api.competition_list_episodes(args.submission_id)]
    # Protocol sampling does not certify completion: live lists may leave agent
    # state UNSPECIFIED, so the replay must independently supply DONE statuses.
    eligible=[e for e in episodes if e['state']=='COMPLETED' and e['type']=='EPISODE_TYPE_PUBLIC'
              and len(e['agents'])==2]
    snapshot={'at':datetime.now(timezone.utc).isoformat(),'source_submission_id':args.submission_id,
              'scope':'Public protocol sample only; no training, strength selection or qualification evidence for our release',
              'episodes':episodes}
    (args.output/'episode-metadata.json').write_text(json.dumps(snapshot,indent=2)+'\n',encoding='utf-8')
    if eligible:
        eid=eligible[0]['id'];api.competition_episode_replay(eid,path=str(args.output),quiet=True)
        path=args.output/f'episode-{eid}-replay.json';body=json.loads(path.read_text(encoding='utf-8'))
        summary={'episode_id':eid,'bytes':path.stat().st_size,'top_level_keys':list(body),
                 'configuration':body.get('configuration'),'last_statuses':[a.get('status') for a in body.get('steps',[[]])[-1]],
                 'metadata':eligible[0],'scope':snapshot['scope']}
        (args.output/'replay-schema.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    else:summary=None
    print(json.dumps({'episode_count':len(episodes),'types':dict(Counter(e['type'] for e in episodes)),
                      'sample':summary},ensure_ascii=True))
