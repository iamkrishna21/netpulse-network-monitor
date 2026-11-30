import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from database.models import Base

ROOT = Path(__file__).resolve().parents[1]


def connect(path=None):
    file = (
        Path(path or os.environ.get("NETPULSE_DB", ROOT / "data" / "netpulse.sqlite3")).expanduser().resolve()
    )
    file.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{file}", connect_args={"check_same_thread": False, "timeout": 5})

    @event.listens_for(engine, "connect")
    def prepare(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")

    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        Base.metadata.create_all(conn)
    return engine, sessionmaker(engine, expire_on_commit=False)
