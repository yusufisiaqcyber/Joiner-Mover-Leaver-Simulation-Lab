import os
from sqlalchemy import create_engine, text
from contextlib import contextmanager

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres:postgres@postgres:5432/identity_db"
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


@contextmanager
def get_conn():
    conn = engine.connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def log_audit(conn, identity_id, action, detail, actor="system"):
    conn.execute(
        text(
            "INSERT INTO audit_log (identity_id, action, detail, actor) "
            "VALUES (:identity_id, :action, :detail, :actor)"
        ),
        {"identity_id": identity_id, "action": action, "detail": detail, "actor": actor},
    )
