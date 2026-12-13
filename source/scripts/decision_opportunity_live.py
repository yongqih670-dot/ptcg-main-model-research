"""Live native replay with witnessed pre-action RNG and untouched action policy."""
from collections import Counter
from ctypes import POINTER,c_int,c_uint32,c_void_p
import json
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.decision_opportunity_probe import rank
from scripts.hs4_register import ROOT,ref,verify

SDK=ROOT/'data/competition/ptcg_engine_playground/ptcgProgram 22'
SOURCE=ROOT/'ptcg_lab/dh2_native_witness.cpp'
VCVARS=Path('C:/Program Files/Microsoft Visual Studio/18/Community/VC/Auxiliary/Build/vcvars64.bat')


def build(output):
    files=[ref(p) for p in sorted(SDK.iterdir()) if p.suffix=='.h' or p.name=='Export.cpp']
    if not VCVARS.is_file() or not files:
        raise FileNotFoundError('The frozen SDK or native Windows compiler is unavailable')
    command=output/'BUILD.cmd'; library=output/'cg.dll'
    command.write_text(f'@echo off\ncall "{VCVARS}" >nul\nif errorlevel 1 exit /b %errorlevel%\n'
        f'cl /nologo /std:c++20 /EHsc /O2 /LD /I"{SDK}" "{SOURCE}" /Fe:"{library}"\n',encoding='ascii')
    with (output/'build.log').open('xb') as stream:
        result=subprocess.run(['cmd.exe','/d','/c',str(command)],cwd=output,stdout=stream,stderr=subprocess.STDOUT,timeout=240)
    if result.returncode or not library.is_file():
        raise ValueError('Native RNG witness build failed. See build.log')
    atomic_json(output/'WITNESS_BUILD.json',{'at':utcnow(),'source':ref(SOURCE),'included_sdk':files,'command':ref(command),
                'compiler_bootstrap_path':str(VCVARS),'library':ref(library),'witness_only':True})
    return library


def instrumentation(output,library):
    from ptcg_lab.opponent_hand_search import NativeSearch
    from kaggle_environments.envs.cabt.cg import sim
    lib=sim.load_lib(str(library.parent))
    lib.DH2SeedBattle.argtypes=[c_void_p,c_uint32];lib.DH2SeedBattle.restype=c_int
    lib.DH2CopyBattleRng.argtypes=[c_void_p,c_void_p];lib.DH2CopyBattleRng.restype=c_int
    lib.DH2CloneBattle.argtypes=[c_void_p];lib.DH2CloneBattle.restype=c_void_p
    return NativeSearch(lib),sim.Battle


class Witness:
    def __init__(self,engine,battle,task):
        self.engine,self.battle,self.task=engine,battle,task
        self.lib=engine.lib
        self.seeded_round=None;self.origin=None;self.shadow=None;self.exact=None
        self.mapping=({},{});self.observed=0;self.stop=None;self.repeated=None
        self.next_window=None;self.window_actual=None;self.shadow_terminal=None;self.clone_terminal=None
        self.saw_opponent=False

    def close(self):
        if self.exact:
            self.lib.BattleFinish(self.exact);self.exact=None
        self.engine.end()

    def native_data(self):
        return json.loads(self.lib.GetBattleData(self.exact).json)

    def observe(self,obs):
        from ptcg_lab.agents import validate_action
        from ptcg_lab.direct_hand_agent import actor_observation
        from ptcg_lab.hs4_replay_audit import exact_world,decision_view,reconcile_visible
        from ptcg_lab.token_features import forced_selection

        current=obs['current']; rd=current['round']; seat=self.task['seat']
        if rd!=self.seeded_round:
            if self.origin is not None and not self.stop and self.shadow_terminal is None:
                self.stop='round_boundary_without_native_terminal'
            if self.lib.DH2SeedBattle(self.battle.battle_ptr,rank(self.task['id'],'actual_rng_seed',rd)&0xffffffff):
                raise ValueError('Cannot enable seeded live witness')
            self.seeded_round=rd
        if self.origin is None and current['yourIndex']==seat and current['turn']>=3 and not forced_selection(obs['select']) and obs['select'].get('deck') is None:
            self.origin=actor_observation(obs)
            private=json.loads(self.lib.VisualizeData(self.battle.battle_ptr))[-1]['current']
            material=exact_world(self.origin,private)
            assert obs['search_begin_input']
            self.shadow=self.engine.begin(obs['search_begin_input'].encode('ascii'),material)
            if self.lib.DH2CopyBattleRng(self.battle.battle_ptr,self.engine.pointer):
                raise ValueError('Cannot couple native RNGs')
            self.exact=self.lib.DH2CloneBattle(self.battle.battle_ptr)
            if not self.exact:
                raise ValueError('Cannot clone a seeded native battle')

        if self.origin is None or self.origin['current']['round']!=rd or self.stop:
            return
        expected=decision_view(obs,self.origin)
        if self.shadow_terminal is not None or self.clone_terminal is not None:
            self.stop='terminal_before_live';return
        clone_status,_=reconcile_visible(expected,decision_view(self.native_data(),self.origin),({},{}))
        status,self.mapping=reconcile_visible(expected,decision_view(self.shadow['observation'],self.origin),self.mapping)
        if clone_status!='matched' or status!='matched':
            self.stop='exact_clone_'+clone_status if clone_status!='matched' else 'search_'+status
            return
        self.observed+=1
        if current['turn']==self.origin['current']['turn']+1 and current['yourIndex']!=seat:
            self.saw_opponent=True
        if self.saw_opponent and self.window_actual is None and current['turn']>self.origin['current']['turn']+1:
            self.window_actual=self.prizes(current)
            self.next_window=self.prizes(self.shadow['observation']['current'])

    def prizes(self,current):
        return [len(p['prize']) for p in current['players']]

    def advance(self,obs,action):
        from ptcg_lab.hs4_replay_audit import decision_view
        from ptcg_lab.agents import validate_action
        if self.origin is None or self.stop or obs['current']['round']!=self.origin['current']['round']:
            return
        validate_action(obs,action); selected=(c_int*len(action))(*action)
        if self.lib.Select(self.exact,selected,len(action)):
            raise ValueError('Live exact clone rejected an official selected action')
        native=self.native_data()['current']
        try:
            next_state=self.engine.step(self.shadow,action)
            if self.repeated is None:
                if self.lib.DH2CopyBattleRng(self.battle.battle_ptr,self.engine.pointer):
                    raise ValueError('Cannot repeat from the same witnessed RNG')
                again=self.engine.step(self.shadow,action)
                self.repeated=next_state['observation']==again['observation']
                next_state=again
            self.shadow=next_state
        except ValueError:
            self.stop='search_legal_rejection';return
        to_record=lambda state:{'winner':state['result'],'remaining_prizes':self.prizes(state)} if state['result']>=0 else None
        self.shadow_terminal=to_record(next_state['observation']['current']);self.clone_terminal=to_record(native)

    def report(self,official):
        if self.origin is None:
            return {'status':'no_root'}
        rd=self.origin['current']['round'];actual=next((g for g in official['games'] if g['round']==rd),None)
        tail={key:actual[key] for key in ('winner','remaining_prizes')} if actual else None
        return {'status':self.stop or 'witnessed','round':rd,'turn':self.origin['current']['turn'],
            'matching_visible_prompts':self.observed,'same_world_action_RNG_repeat':self.repeated,
            'search_terminal_exact':bool(tail and not self.stop and self.shadow_terminal==tail),
            'live_clone_terminal_exact':bool(tail and not self.stop and self.clone_terminal==tail),
            'following_opponent_window_checked':self.window_actual is not None,
            'following_opponent_window_exact':self.window_actual is not None and self.window_actual==self.next_window,
            'factual_winner':tail['winner'] if tail else None}


def live_worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandAgent,DirectHandOpponent,DirectHandRuntime
    from ptcg_lab.evaluate import play_series,load_official

    torch.set_num_threads(1)
    work=read_json(parameters);contract=read_json(verify(work['protocol'])); frozen=read_json(verify(contract['DH1_formal_binding']))
    schedule=read_json(verify(work['live_schedule'])); report=parameters.parent
    library=build(report); actual=load_official(report)
    from kaggle_environments.envs.cabt import cabt
    engine,battle=instrumentation(report,library); runtime=DirectHandRuntime(ROOT,frozen)
    rows=[];journal=report/'LIVE_WITNESS.jsonl'
    with patch.object(cabt,'get_lib',lambda version:engine.lib):
        for task in schedule['tasks']:
            if time.time()>=work['deadline_unix']-90:
                raise TimeoutError('Timed technical live corroboration')
            audit=Witness(engine,battle,task)
            class Ours(DirectHandAgent):
                def choose(self,obs):
                    if obs.get('select') is None:return super().choose(obs)
                    audit.observe(obs); action=super().choose(obs);audit.advance(obs,action);return action
            class Other(DirectHandOpponent):
                def choose(self,obs):
                    if obs.get('select') is None:return super().choose(obs)
                    audit.observe(obs); action=super().choose(obs);audit.advance(obs,action);return action
            try:
                sid=2*task['id']+task['seat']; config={'candidate':{'id':'DH1'},'reference':frozen['opponents'][task['opponent']],
                    'cell_id':task['opponent'],'policy_seed':task['policy_seed']-2*sid,'save_replays_first':0,'PF1_stream_replay':True}
                result=play_series(actual,config,sid,report,candidate_factory=lambda spec,deck,seat,seed:Ours(runtime,seat,task),reference_factory=Other)
                if result['statuses']!=['DONE','DONE']:
                    raise ValueError('The independent live corroboration did not finish an official BO3')
                row={'task':task,**audit.report(result),'official_BO3_result':result['result'],
                    'source_trace_sha256':result['policy_diagnostics'][task['seat']][0]['actor_trace_sha256']}
                rows.append(row);append_series(journal,row)
                atomic_json(report/'PROGRESS.json',{'at':utcnow(),'complete_sources':len(rows),'total_sources':len(schedule['tasks'])})
            finally:
                audit.close()
    counts=Counter(r['status'] for r in rows)
    totals={'source_BO3':len(rows),'source_traces':len({r['source_trace_sha256'] for r in rows}),'statuses':dict(counts),
             'root_checked':sum(r['status']!='no_root' for r in rows),'next_visible_transition_checked':sum(r.get('matching_visible_prompts',0)>=2 for r in rows),
             'same_world_action_RNG_repeat':sum(bool(r.get('same_world_action_RNG_repeat')) for r in rows),
             'search_terminal_exact':sum(bool(r.get('search_terminal_exact')) for r in rows),
             'live_clone_terminal_exact':sum(bool(r.get('live_clone_terminal_exact')) for r in rows),
             'opponent_window_checked':sum(bool(r.get('following_opponent_window_checked')) for r in rows),
             'opponent_window_exact':sum(bool(r.get('following_opponent_window_exact')) for r in rows),
             'journal':ref(journal),'build':ref(report/'WITNESS_BUILD.json'),'fixture_only':True}
    atomic_json(report/'LIVE_WITNESS_RESULT.json',totals);print(json.dumps(totals),flush=True)
