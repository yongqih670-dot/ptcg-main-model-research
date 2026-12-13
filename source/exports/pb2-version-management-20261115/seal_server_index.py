from pathlib import Path
import json,subprocess
base=Path('/srv/storage4/project_user/ptcg-hybrid-v3/code-worktrees')
repo=base/'pb2-archive-20261115'
status=json.loads((base/'PB2_PUBLICATION_STATUS.json').read_text())
p=repo/'research/pb2/EXPERIMENT_INDEX.json';index=json.loads(p.read_text())
index.update(server_source_commit=status['server_source_commit'],prepared_public_commit=status['prepared_public_commit'],github_publication_complete=False,publication_status_receipt='../../../PB2_PUBLICATION_STATUS.json')
p.write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n')
(base/'README.md').write_text('''# PTCG versioned archives

PB2 completed source: `pb2-archive-20261115/` (Git branch `archive/pb2-20261115`).
Original source tag: `pb2-source-20261115`. Arm pointers: `experiment/pb2-c`, `experiment/pb2-d`.
Unified experiment index: `pb2-archive-20261115/research/pb2/EXPERIMENT_INDEX.json`.
Current publication state: `PB2_PUBLICATION_STATUS.json`; GitHub upload is NOT complete.
Private exact-source receipt: `PB2_SOURCE_VERSION_RECEIPT.json`.

The historical production code checkout remains unchanged. All jobs and their weights,
checkpoints and recovery references remain in the original jobs tree. Do not run training
from an archival checkout. Do not delete source/failed-job dependencies based on age alone.
''')
subprocess.run(['git','-C',str(repo),'add','research/pb2/EXPERIMENT_INDEX.json'],check=True)
subprocess.run(['git','-C',str(repo),'commit','-m','Link PB2 private source and prepared public version; record pending publication'],check=True,stdout=subprocess.DEVNULL)
head=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
assert not subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip()
status['server_management_commit']=head
(base/'PB2_PUBLICATION_STATUS.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'management_commit':head,'source_commit':status['server_source_commit'],'github_publication_complete':False,'worktree_clean':True}))
