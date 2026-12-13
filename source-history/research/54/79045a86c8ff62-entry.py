import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
source=pathlib.Path(__file__).with_name('run_job.py').read_bytes()
exec(compile(source,str(ROOT/'run_job.py'),'exec'),{'__file__':str(ROOT/'run_job.py'),'__name__':'__main__'})
