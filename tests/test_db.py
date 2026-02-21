import os
import tempfile
import sqlalchemy
from app import db, models

def test_sync_init_db_creates_file(tmp_path):
    db_path = tmp_path / "test.db"
    # override DB_URL temporarily
    prev = os.environ.get("DB_URL")
    os.environ["DB_URL"] = f"sqlite:///{db_path}"
    try:
        db.sync_init_db()
        assert db_path.exists()
    finally:
        if prev is None:
            del os.environ["DB_URL"]
        else:
            os.environ["DB_URL"] = prev
