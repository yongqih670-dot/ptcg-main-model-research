"""Public-observation IPC for frozen policies with incompatible Python packages."""
import hashlib,json,multiprocessing,sys,traceback
from pathlib import Path
from .agents import ProtocolAgent

def _child(connection,spec,deck,seat,seed):
    from .public_agent import create_agent
    agent=None
    try:
        agent=create_agent(spec,deck,seat,seed)
        connection.send({'event':'ready','identity':getattr(agent,'identity',{'id':agent.name})})
        while True:
            request=connection.recv()
            if request['command']=='close':
                agent.close();connection.send({'event':'closed','diagnostics':getattr(agent,'diagnostics',[])})
                break
            try:
                observation=request['observation'];assert observation.get('search_begin_input') is None
                action=agent.choose(observation)
                module=sys.modules.get('ptcg');package_root=str(Path(module.__file__).resolve().parents[1]) if module else None
                connection.send({'event':'action','action':action,'package_root':package_root,
                    'observation_sha256':hashlib.sha256(json.dumps(observation,sort_keys=True,separators=(',',':')).encode()).hexdigest()})
            except BaseException:
                connection.send({'event':'error','traceback':traceback.format_exc()})
    except EOFError:pass
    except BaseException:
        try:connection.send({'event':'error','traceback':traceback.format_exc()})
        except (BrokenPipeError,EOFError,OSError):pass
    finally:
        if agent is not None:agent.close()
        connection.close()

class IsolatedPolicy(ProtocolAgent):
    """Keep original policy equations/state in one owned child per complete BO3."""
    def __init__(self,spec,fallback_deck,seat,seed):
        if isinstance(spec,dict):
            folder=Path(__file__).resolve().parents[1]/spec['path']
            deck=list(map(int,(folder/'deck.csv').read_text(encoding='utf-8-sig').split()))
            name=spec['id']
        else:deck=fallback_deck;name=spec
        super().__init__('first',deck,seat,seed);self.name=name;self.diagnostics=[];self.last_action_proof=None
        context=multiprocessing.get_context('spawn');self.connection,remote=context.Pipe()
        self.process=context.Process(target=_child,args=(remote,spec,deck,seat,seed),daemon=True)
        self.process.start();remote.close()
        try:
            ready=self._receive();assert ready['event']=='ready';self.identity={**ready['identity'],'separate_policy_process':True}
        except BaseException:self.close();raise
    def _receive(self):
        if not self.connection.poll(120):raise TimeoutError('Owned isolated public policy did not respond within120s')
        response=self.connection.recv()
        if response['event']=='error':raise RuntimeError('Original isolated policy failed:\n'+response['traceback'])
        return response
    def choose(self,observation):
        public=dict(observation);public['search_begin_input']=None
        public=json.loads(json.dumps(public))
        self.connection.send({'command':'action','observation':public});response=self._receive();assert response['event']=='action'
        expected=hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        assert response['observation_sha256']==expected
        self.last_action_proof={k:v for k,v in response.items() if k!='action'}
        return response['action']
    def close(self):
        process=getattr(self,'process',None)
        if process is None:return
        try:
            if process.is_alive():
                self.connection.send({'command':'close'})
                if self.connection.poll(3):
                    response=self.connection.recv()
                    if response.get('event')=='closed':self.diagnostics=response['diagnostics']
                process.join(3)
            if process.is_alive():process.terminate();process.join(3)
            if process.is_alive():process.kill();process.join(3)
        finally:self.connection.close();self.process=None
