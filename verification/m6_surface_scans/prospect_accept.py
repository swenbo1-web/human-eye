"""Run the frozen worker with only the ticket field-name adapter loaded."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import ensure_isolated,pin,need
import prospect_names
import prospect_worker

if __name__=='__main__':
    ensure_isolated()
    prospect_names.install()
    record=pin(sys.argv[3])
    need(record['sha256']==sys.argv[4])
    prospect_worker.run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),record)
