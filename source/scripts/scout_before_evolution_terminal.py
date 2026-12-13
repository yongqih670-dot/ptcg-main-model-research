"""Score the fixed Recon Directive and original evolution sequence to terminal."""
from collections import Counter
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts import main_action_worker as common
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import ref,verify
from scripts.looking_action_worker import BranchOpponent
from scripts.main_sequence_discovery import available,pokemon
from scripts.panel_response_worker import branch,native_root
from scripts.scout_before_evolution_worker import FAMILY,find_evolution


def proposal(observation,action):
    draft,_=available(observation,action)
    return [draft[1]['index']] if draft and draft[0]==FAMILY else None


class EvolutionContinuation:
    """The actor only overrides the first normal menu after the registered draw."""
    def __init__(self,actor,view,base):
        self.actor=actor
        current=view['current']
        self.turn=(current['round'],current['turn'],current['yourIndex'])
        option=view['select']['option'][base[0]]
        own=current['players'][current['yourIndex']]
        self.card_serial=own['hand'][option['index']]['serial']
        self.source_serial=pokemon(own,option['inPlayArea'],option['inPlayIndex'])['serial']
        self.pending=True
        self.committed=False

    def choose(self,view):
        action=self.actor.choose(view)
        if not self.pending:
            return action
        current=view['current']
        if (current['round'],current['turn'],current['yourIndex'])!=self.turn:
            self.pending=False
        elif view['select']['context']==0:
            self.pending=False
            evolutionary=find_evolution(view,self.source_serial,self.card_serial)
            if evolutionary is not None:
                self.committed=True
                return evolutionary
        elif view['select']['context']!=7:
            self.pending=False
        return action


def native_grid(engine,origin,token,worlds,actions,snapshot,task,binding,prefix,rule,learned,check,conditioned_hand=None):
    results=[]
    missing=Counter()
    for world,seed in zip(*worlds,strict=True):
        check()
        try:
            root=native_root(engine,origin,token,world,seed)
            if conditioned_hand is not None and Counter(world[4])!=Counter(conditioned_hand):
                raise ValueError('A hand score bank returned a different multiset')
            visible=decision_view(root['observation'],origin)
            pair=[]
            for i,first in enumerate(actions):
                opponent=BranchOpponent(task,binding,prefix)
                try:
                    actor=clone(snapshot) if not i else EvolutionContinuation(clone(snapshot),visible,actions[0])
                    outcome=branch(engine,root,origin,first,actor,opponent,rule,seed,check,True,())
                    pair.append([outcome['terminal'],outcome['risk'],outcome['steps']])
                    if i and not actor.committed:
                        missing['planned_evolution_not_selected']+=1
                except ValueError as exc:
                    missing[type(exc).__name__]+=1
                    pair.append([None,None,0])
                finally:
                    opponent.close()
            results.append(pair)
        except ValueError as exc:
            missing[type(exc).__name__]+=1
            results.append([[None,None,0],[None,None,0]])
        finally:
            engine.end()
    return {'panel':results,'unavailable_branches':dict(missing)}


def worker(path):
    parameters=read_json(path)
    plan=read_json(verify(parameters['binding']))
    for component in plan['runtime']:
        verify(component)
    settings=read_json(verify(plan['calibration_protocol']))
    binding=read_json(verify(settings['official_formal_binding']))
    runtime,engine,prior=components(settings)
    folder=path.parent
    journal=folder/'LABELS.jsonl'
    banks=folder/'BANKS.jsonl'
    def check():
        if time.time()>=parameters['deadline']-30:
            raise TimeoutError('Recon Directive terminal lane reached its hard deadline')
    for i,case in enumerate(parameters['cases'],1):
        check()
        tick=time.monotonic()
        with patch.object(common,'alternative',proposal),patch.object(common,'native_grid',native_grid):
            scored=common.evaluate(case,runtime,binding,engine,prior,plan,check,lambda r:append_series(banks,r))
        append_series(journal,{**scored,'elapsed_seconds':time.monotonic()-tick})
        atomic_json(folder/'PROGRESS.json',{'at':utcnow(),'complete':i,'target':len(parameters['cases'])})
    atomic_json(folder/'RESULT.json',{'journal':ref(journal),'banks':ref(banks) if banks.exists() else None})


def smoke():
    from scripts.hs4_register import AUTONOMY
    from scripts.main_action_discovery import STUDY

    state=read_json(AUTONOMY/'state.json')
    old=read_json(verify(state['forward_phases']['DH7']['sequence_mechanics_binding']))
    settings=read_json(verify(old['calibration_protocol']))
    binding=read_json(verify(settings['official_formal_binding']))
    runtime,engine,prior=components(settings)
    source=read_json(verify(old['native_fixtures']))['cases'][0]
    root=source['root']
    case={'source':source['source'],'task':source['task'],
          'root':{**root,'base':root['baseline'],'alternative':root['proposed']}}
    deadline=time.monotonic()+420
    def check():
        if time.monotonic()>deadline:
            raise TimeoutError('Archived scout-order terminal smoke exceeded its deadline')
    results=[]
    with patch.object(common,'alternative',proposal),patch.object(common,'native_grid',native_grid):
        value=common.evaluate(case,runtime,binding,engine,prior,{'gap':.025,'batches_per_hand':1,'worlds_per_batch':2},check,results.append)
    if (len(results)!=2 or any(x.get('unavailable_branches') for x in results)
            or any(s['complete_worlds']!=2 for s in value['statistics'].values())):
        raise ValueError('Both original hand conditions must execute the bound sequence')
    fixture=STUDY/'SCOUT_EVOLVE_TERMINAL_FIXTURE.json'
    if fixture.exists():
        raise FileExistsError(fixture)
    atomic_json(fixture,{'at':utcnow(),'historical_fixture_only':True,'strength_credit':0,
                         'runtime':ref(Path(__file__).resolve()),'audited_score_banks':results,'scored':value})
    print(ref(fixture),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='--smoke':
        smoke()
    else:
        worker(Path(sys.argv[1]).resolve())
