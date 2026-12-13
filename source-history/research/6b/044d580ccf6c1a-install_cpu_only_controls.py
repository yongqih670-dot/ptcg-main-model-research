"""Only new namespace bytes change. No GPU admission or frozen edits."""
import ast, pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
(ROOT/'accounting.py').write_bytes(b'from accounting_cpu import *\n')
p=ROOT/'archive_controller.py';text=p.read_text(encoding='utf-8')
old="   if answer.get('event')!='archive_reply' or answer.get('op')!=op:raise ValueError('Fenced archive response differs')"
new="""   if answer.get('event')=='final':
    terminal=answer.get('report',{})
    (out/'terminal-event.json').write_text(json.dumps(answer,indent=2),encoding='utf-8')
    (out/'terminal-report.json').write_text(json.dumps(terminal,indent=2),encoding='utf-8')
    raise RuntimeError('Remote terminal during '+op+': native returncode='+str(terminal.get('returncode'))+'; '+str(terminal.get('stderr',''))[-3000:])
"""+old
assert text.count(old)==1;text=text.replace(old,new)
ast.parse(text);p.write_text(text,encoding='utf-8')
print('CPU-only controls installed; GPU remains rejected locally and remotely.')
