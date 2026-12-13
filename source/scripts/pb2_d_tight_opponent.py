"""Isolate frozen opponent packages and reuse only immutable weights per lane."""
import multiprocessing
import traceback
from pathlib import Path

from ptcg_lab.agents import ProtocolAgent
from ptcg_lab.replay_data import actor_observation

ROOT=Path(__file__).resolve().parents[1]


def child(connection,spec):
    import torch
    from ptcg_lab.public_agent import create_agent

    torch.set_num_threads(1)
    model=features=agent=None
    try:
        while True:
            cmd,body=connection.recv()
            if cmd=='begin':
                if agent is not None: raise ValueError('Original opponent appeared to span two simultaneous BO3')
                seat,seed=body; agent=create_agent(spec,None,seat,seed)
                if model is not None:
                    agent.model,agent.features=model,features
                connection.send(('ready',agent.identity))
            elif cmd=='action':
                if body.get('search_begin_input') is not None:
                    raise ValueError('An opaque native token crossed the original public opponent boundary')
                action=agent.choose(body)
                if spec['kind']=='zone_memory_rl' and model is None and agent.model is not None:
                    model,features=agent.model,agent.features
                connection.send(('action',action))
            elif cmd=='finish':
                agent.close()
                connection.send(('ended',getattr(agent,'diagnostics',[])))
                agent=None
            elif cmd=='stop':
                break
    except (EOFError,BrokenPipeError):
        pass
    except Exception:
        connection.send(('error',traceback.format_exc()))
    finally:
        if agent is not None: agent.close()
        connection.close()


class Gateway:
    def __init__(self):
        self.spec=None; self.pipe=None; self.process=None

    def begin(self,spec,seat,seed):
        if self.spec!=spec:
            self.close()
            context=multiprocessing.get_context('spawn'); self.pipe,far=context.Pipe()
            self.process=context.Process(target=child,args=(far,spec),daemon=True)
            self.process.start(); far.close(); self.spec=spec
        self.pipe.send(('begin',(seat,seed)))
        return self.read('ready')

    def read(self,kind):
        if not self.pipe.poll(120): raise TimeoutError('The same owned public opponent did not respond in 120 seconds')
        op,x=self.pipe.recv()
        if op!=kind: raise RuntimeError(f'Frozen public opponent protocol failed ({op}): {x}')
        return x

    def close(self):
        if self.process is None:return
        try:
            if self.process.is_alive():
                self.pipe.send(('stop',None)); self.process.join(4)
        except (EOFError,BrokenPipeError,OSError):
            pass
        finally:
            if self.process.is_alive(): self.process.terminate(); self.process.join(4)
            self.pipe.close(); self.spec=self.pipe=self.process=None


class Opponent(ProtocolAgent):
    def __init__(self,gateway,spec,seat,seed,on_close=None):
        path=ROOT/spec['path']/'deck.csv'
        deck=list(map(int,path.read_text(encoding='utf-8-sig').split()))
        super().__init__('first',deck,seat,seed)
        self.gateway=gateway; self.name=spec['id']; self.diagnostics=[]; self.on_close=on_close
        self.identity={**gateway.begin(spec,seat,seed),'separate_policy_process':True}

    def choose(self,observation):
        public=actor_observation(observation); public['search_begin_input']=None
        self.gateway.pipe.send(('action',public))
        return self.gateway.read('action')

    def close(self):
        self.gateway.pipe.send(('finish',None))
        self.diagnostics=self.gateway.read('ended')
        if self.on_close:
            self.on_close(bool(self.invalid or any(d.get('random_fallback_calls',0) for d in self.diagnostics)))
