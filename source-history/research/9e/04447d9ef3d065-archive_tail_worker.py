import pathlib,runpy,sys
sys.argv=['checkpoint_watchdog.py','--cpu-archive-tail']
runpy.run_path(str(pathlib.Path(__file__).resolve().parent/'checkpoint_watchdog.py'),run_name='__main__')
