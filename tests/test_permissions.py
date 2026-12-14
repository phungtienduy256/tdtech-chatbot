import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["USE_LLM"] = "false"
from scripts import test_permissions as tp

def test_phan_quyen_day_du():
    res = tp.run()
    failed = [(n, d) for n, ok, d in res if not ok]
    assert not failed, failed
