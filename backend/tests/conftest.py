"""Use workspace-local scratch space on restricted Windows installations."""
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.fixture
def tmp_path():
    # Normal mkdir avoids Windows ACL changes by pytest temporary-dir machinery.
    # Retain scratch files under ignored reports/ for inspection after a failure.
    path = Path(__file__).resolve().parents[2] / "reports" / "test-scratch" / uuid4().hex
    path.mkdir(parents=True)
    return path
