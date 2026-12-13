import pathlib,sys,time
mode=sys.argv[1];p=pathlib.Path(sys.argv[2])
if mode!='no-request':p.write_text('REQUEST',encoding='utf-8')
print('LOCAL_CPU_FIXTURE',flush=True)
time.sleep(.02 if mode=='normal' else 2)
