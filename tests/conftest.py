import os
import tempfile
from pathlib import Path

os.environ.setdefault("ROOM_TURN_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
