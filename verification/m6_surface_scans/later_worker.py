"""Run a single P-style stream or the shared prior, with the recorded name adapter."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,need,ensure_isolated
import prospect_worker as worker
import prospect_names


if __name__=='__main__':
    ensure_isolated()
    prospect_names.install()
    data=pin(sys.argv[3])
    need(data['sha256']==sys.argv[4])
    worker.run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),data)
