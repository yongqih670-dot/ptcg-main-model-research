"""Chronological official-replay labels; private truth never constructs actor input."""
from pathlib import Path
from collections import Counter
import ast,copy,hashlib,json
from .replay_data import actor_observation
from .agents import validate_action

SCHEMA='HS1_public_input_private_target_v2'


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def _enum_tables():
    # Reading declarations avoids loading a native game merely to decode enums.
    tree=ast.parse((Path(__file__).parent/'public_cg/api.py').read_text(encoding='utf-8-sig'))
    normalize=lambda value:''.join(c for c in value.lower() if c.isalnum())
    result={}
    for node in tree.body:
        if isinstance(node,ast.ClassDef) and node.name in ('SelectContext','SelectType','OptionType'):
            values={}
            for item in node.body:
                if not isinstance(item,ast.Assign) or not isinstance(item.targets[0],ast.Name):continue
                value=ast.literal_eval(item.value)
                if isinstance(value,tuple) and len(value)==1:value=value[0]
                if isinstance(value,int):values[normalize(item.targets[0].id)]=value
            result[node.name]=values
    return result


ENUMS=_enum_tables()


def canonical_selection(selection):
    value=copy.deepcopy(selection)
    def cast(item,kind):
        if isinstance(item,int):return item
        return ENUMS[kind][''.join(c for c in item.lower() if c.isalnum())]
    value['context']=cast(value['context'],'SelectContext');value['type']=cast(value['type'],'SelectType')
    for option in value['option']:option['type']=cast(option['type'],'OptionType')
    return value


def _card_id_serial(cards):
    return sorted((int(card['id']),int(card['serial'])) for card in cards or [] if card is not None)


def extract_aligned(episode,episode_id,*,native_archive=False):
    if (episode.get('name')!='cabt' or episode.get('configuration',{}).get('version')!=2
            or episode['configuration'].get('bo')!=3 or episode.get('statuses')!=['DONE','DONE']):
        raise ValueError('Require explicit CABT version2, complete official BO3')
    official_id=episode.get('info',{}).get('EpisodeId')
    if native_archive:
        if official_id is not None or len(episode_id)!=64 or any(c not in '0123456789abcdef' for c in episode_id):
            raise ValueError('Native replay requires the authenticated archive member SHA-256 as source identity')
    elif str(official_id)!=str(episode_id):
        raise ValueError('Official EpisodeId differs; UUID is not source identity')
    steps=episode['steps'];decks={};decisions=[]
    for step_id,step in enumerate(steps[:-1]):
        for seat,item in enumerate(step):
            if item.get('status')!='ACTIVE':continue
            observation=item['observation'];action=steps[step_id+1][seat]['action']
            if isinstance(action,dict):action=action['action']
            validate_action(observation,action)
            if observation.get('select') is None:
                if len(action)!=60 or seat in decks and decks[seat]!=action:raise ValueError('Missing or changing own submitted deck')
                decks[seat]=list(action);continue
            if seat not in decks or observation['current']['yourIndex']!=seat:raise ValueError('Actor seat/deck mismatch')
            public=actor_observation(observation)
            opponent=public['current']['players'][1-seat]
            if any(card is not None and card!=0 for card in opponent.get('hand') or []):raise ValueError('Opponent private hand appears in actor view')
            decisions.append((step_id,seat,public,list(action),decks[seat]))
    if set(decks)!={0,1}:raise ValueError('Both own submissions required')
    frames=steps[0][0].get('visualize')
    if not isinstance(frames,list) or not frames:raise ValueError('No native visualization truth')
    output=[];buffer=[];decision_index=0;round_id=1;games=[];native_rounds=Counter()
    for visual_index,frame in enumerate(frames):
        truth=frame['current'];native_rounds[str(truth.get('round'))]+=1
        if frame.get('ver')!=2:raise ValueError('Visualization version differs')
        winner=truth['result']
        if winner>=0:
            if winner not in (0,1,2) or not buffer:raise ValueError('Unexpected terminal boundary or empty game')
            games.append({'round':round_id,'winner':winner,'terminal_visual_index':visual_index})
            for actor,target in buffer:
                target.update(game_outcome=1 if winner==2 else 2*int(winner==actor['seat']),terminal_visual_index=visual_index)
                output.append((actor,target))
            buffer=[];round_id+=1;continue
        if decision_index>=len(decisions) or visual_index+1>=len(frames):raise ValueError('Unmatched private decision frame')
        step_id,seat,public,action,own_deck=decisions[decision_index];current=public['current'];following=frames[visual_index+1]
        if current['round']!=round_id:raise ValueError('BO3 round differs from terminal-derived chronology')
        for key in ('turn','yourIndex','turnActionCount','firstPlayer'):
            if current[key]!=truth[key]:raise ValueError('Current-state chronology mismatch: '+key)
        if canonical_selection(frame['select'])!=public['select']:raise ValueError('Full current context/options differ')
        if actor_observation(following.get('obs',{}))!=public:raise ValueError('Next-frame exact public observation differs')
        if following.get('selected')!=action:raise ValueError('Next-frame executed action differs')
        for physical_seat in (0,1):
            a=current['players'][physical_seat];t=truth['players'][physical_seat]
            if a['handCount']!=t['handCount'] or a['deckCount']!=t['deckCount'] or len(a['prize'])!=len(t['prize']):raise ValueError('Current public card counts differ')
        if _card_id_serial(current['players'][seat].get('hand'))!=_card_id_serial(truth['players'][seat].get('hand')):raise ValueError('Current own hand differs')
        hand=truth['players'][1-seat].get('hand')
        if hand is None or any(card is None for card in hand):raise ValueError('Missing current private hand target')
        actual=[int(card['id']) for card in hand]
        if len(actual)!=current['players'][1-seat]['handCount']:raise ValueError('Current target hand count differs')
        identity=f'{episode_id}:{step_id}:{seat}'
        actor={'id':identity,'episode_id':str(episode_id),'step':step_id,'seat':seat,'round':round_id,
            'own_deck':list(own_deck),'observation':public,'train_eligible':current['turn']>0}
        target={'id':identity,'opponent_hand':actual,'opponent_hand_serials':[int(card['serial']) for card in hand],
            'visual_index':visual_index,'public_sha256':canonical_sha(public),'action_sha256':canonical_sha(action)}
        # Deployment observes setup choices too. Keep their public events while
        # masking their losses, so beliefs/history match the real agent.
        buffer.append((actor,target))
        decision_index+=1
    if buffer or decision_index!=len(decisions) or len(games) not in (2,3):raise ValueError('Incomplete decision/game lifecycle')
    wins=Counter(g['winner'] for g in games);series_winner=0 if wins[0]>wins[1] else 1 if wins[1]>wins[0] else 2
    rewards=[0,0] if series_winner==2 else [1,-1] if series_winner==0 else [-1,1]
    if episode['rewards']!=rewards:raise ValueError('Terminal games disagree with official BO3 result')
    return output,{'aligned_decisions':decision_index,'training_frames':sum(a['train_eligible'] for a,t in output),'complete_games':games,
        'native_local_round_fields':dict(native_rounds),'rounds_rebuilt_from_terminal_boundaries':True,
        'exact_next_observation_action_and_current_selection_checked':True,'actor_and_private_targets_separate':True}
