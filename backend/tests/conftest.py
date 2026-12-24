"""Use workspace-local scratch space on restricted Windows installations with clean teardown."""
import shutil
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.fixture
def tmp_path():
    path = Path(__file__).resolve().parents[2] / "reports" / "test-scratch" / uuid4().hex
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
