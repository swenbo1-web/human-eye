from pathlib import Path, PurePosixPath
from hashlib import sha256,file_digest
from zipfile import ZipFile
import json,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OLD=Path(r'D:/HumanEye/runs/M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/review/admin')
sys.path.insert(0,str(OLD))
from run_task_only import read,save,digest
import verify_history as history
history.ROOT=ROOT
history.HERE=HERE
history.main()
