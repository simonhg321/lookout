import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

# Set before db/passkeys are imported anywhere.
os.environ["LOOKOUT_RP_ID"] = "localhost"
os.environ["LOOKOUT_ORIGIN"] = "http://localhost"

import pytest  # noqa: E402


@pytest.fixture
def con(tmp_path, monkeypatch):
    import db
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "lookout.db"))
    c = db.connect()
    yield c
    c.close()
