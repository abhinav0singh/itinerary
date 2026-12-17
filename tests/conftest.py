import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), os.path.join(str(ROOT), "services", "common")):
    if p not in sys.path:
        sys.path.insert(0, p)

PROCESSED = ROOT / "data" / "processed"


def need(path: Path):
    if not path.exists():
        pytest.skip(f"{path.name} not built (run the data pipeline)")
    return path
