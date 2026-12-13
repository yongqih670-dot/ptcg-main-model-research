import json,os,pathlib,time
p=pathlib.Path(__file__).resolve().parent
(p/'fixture-start.json').write_text(json.dumps({'pid':os.getpid(),'uid':os.getuid(),'science_credit':0,'GPU_work':False,'optimizer_steps':0,'at_unix':time.time()}))
time.sleep(40)
