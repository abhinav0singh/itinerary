import os
import sys
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "services", "common")):
    if p not in sys.path:
        sys.path.insert(0, p)

PROCESSED = Path(ROOT) / "data" / "processed"


def need(path: Path):
    if not path.exists():
        pytest.skip(f"{path.name} not built (run the data pipeline)")
    return path
