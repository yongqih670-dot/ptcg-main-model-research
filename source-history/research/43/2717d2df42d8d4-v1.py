"""Independent, versioned report consumer outside primary measurement."""
import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from case_evidence import witness
from round_scope import save
import json
index=int(sys.argv[1]);output=pathlib.Path(sys.argv[2]);expected=ROOT/'reports'/('case-'+str(index))
if output.parent.resolve()!=expected.resolve() or output.exists():raise ValueError('Only a new independent case report output')
try:save(output,witness(index))
except BaseException as error:
 category='REPORT_PARSE_OR_CONSUMER_ERROR' if isinstance(error,(json.JSONDecodeError,KeyError,TypeError,AttributeError)) else 'DOMAIN_OR_INTEGRITY_GATE' if isinstance(error,ValueError) else 'REPORT_CONSUMER_ERROR'
 save(output.with_suffix('.failure.json'),{'category':category,'type':type(error).__name__,'error':str(error),'original_timer_unchanged':True});raise
