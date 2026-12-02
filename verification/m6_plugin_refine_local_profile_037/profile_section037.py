"""Load the unchanged arithmetic that passed the 037 native replay."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_profile import compare_profiles
