"""Run the precommitted input pack in a fresh interpreter. Fixture-generation modules also use the former installation and belong outside the candidate process."""
from pathlib import Path
import sys
import json
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREVIOUS=ROOT.parent/'M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
sys.path.insert(0,str(PREVIOUS/'review/admin'))
from contour_review import prior
SITE=ROOT/'install/candidate-site'
sys.path.insert(0,str(SITE))
from human_eye_plugin import observation_focus
def digest(path):return sha256(path.read_bytes()).hexdigest()
admit=json.loads((ROOT/'review/ADMISSION.json').read_bytes())
for key,path in [('reserved_index_sha256',HERE/'holdout_inputs/INDEX.json'),('reserved_truth_sha256',HERE/'TRUTH.json'),('reserved_installed_baseline_sha256',HERE/'A_RESULT.json')]:
    assert digest(path)==admit[key]
assert Path(observation_focus.__file__).resolve().is_relative_to(SITE.resolve())
assert not (HERE/'holdout_runs/B').exists()
prior.run(HERE,'B',SITE)
