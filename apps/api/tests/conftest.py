"""Pytest configuration: isolated temporary database and local storage per test session."""

import os
import tempfile
from pathlib import Path

_TEST_TMP_DIR = Path(tempfile.mkdtemp(prefix="momentra_test_"))
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_TMP_DIR / 'test.db').as_posix()}"
os.environ["LOCAL_STORAGE_PATH"] = (_TEST_TMP_DIR / "storage").as_posix()
