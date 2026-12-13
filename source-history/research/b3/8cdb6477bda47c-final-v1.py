"""Independent final report version, preserves all original case measurements."""
import pathlib,sys,json
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
import performance
from round_scope import save
output=pathlib.Path(sys.argv[1])
if output.parent.resolve()!=(ROOT/'reports').resolve() or output.exists():raise ValueError('New independent final report target required')
original_save=performance.save
def report_save(path,value):
 if pathlib.Path(path)!=ROOT/'reports/FINAL_PERFORMANCE.json':raise ValueError('Independent final tool may only write its own report')
 save(output,value)
performance.save=report_save
try:performance.report()
except BaseException as error:
 category='REPORT_PARSE_OR_CONSUMER_ERROR' if isinstance(error,(json.JSONDecodeError,KeyError,TypeError,AttributeError)) else 'DOMAIN_OR_INTEGRITY_GATE' if isinstance(error,ValueError) else 'REPORT_CONSUMER_ERROR'
 save(output.with_suffix('.failure.json'),{'category':category,'type':type(error).__name__,'error':str(error)});raise
finally:performance.save=original_save
