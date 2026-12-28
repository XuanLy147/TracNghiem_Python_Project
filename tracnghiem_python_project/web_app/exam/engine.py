"""Compatibility import; business logic shared with the local desktop app."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from shared import exam_engine as _implementation
sys.modules[__name__] = _implementation
