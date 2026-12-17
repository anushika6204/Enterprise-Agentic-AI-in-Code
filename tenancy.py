import sqlite3
from pathlib import Path
from threading import Lock


DB_PATH = Path(__file__).with_name("enterprise.db")
_lock = Lock()
DB = sqlite3.connect(DB_PATH, check_same_thread=False)
DB.row_factory = sqlite3.Row
SAFE_TABLES = {"tickets", "documents", "invoices"}


def init_db() -> None:
    with _lock:
        DB.execute(
            "CREATE TABLE IF NOT EXISTS tickets "
            "(id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, subject TEXT NOT NULL)"
        )
        DB.execute(
            "CREATE TABLE IF NOT EXISTS documents "
            "(id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, title TEXT NOT NULL)"
        )
        DB.execute(
            "CREATE TABLE IF NOT EXISTS invoices "
            "(id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, amount REAL NOT NULL)"
        )
        DB.commit()


def seed_data() -> None:
    init_db()
    with _lock:
        if DB.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == 0:
            DB.executemany(
                "INSERT INTO tickets (tenant_id, subject) VALUES (?, ?)",
                [
                    ("tenant_a", "Tenant A ticket"),
                    ("tenant_b", "Tenant B confidential ticket"),
                ],
            )
            DB.executemany(
                "INSERT INTO documents (tenant_id, title) VALUES (?, ?)",
                [("tenant_a", "A plan"), ("tenant_b", "B plan")],
            )
            DB.executemany(
                "INSERT INTO invoices (tenant_id, amount) VALUES (?, ?)",
                [("tenant_a", 10.0), ("tenant_b", 20.0)],
            )
            DB.commit()


def reset_db() -> None:
    with _lock:
        DB.execute("DROP TABLE IF EXISTS tickets")
        DB.execute("DROP TABLE IF EXISTS documents")
        DB.execute("DROP TABLE IF EXISTS invoices")
        DB.commit()
    seed_data()


def query(
    tenant_id: str, table: str, where: str = "1=1", params: tuple = ()
) -> list[dict]:
    if table not in SAFE_TABLES:
        raise ValueError(f"table not allowlisted: {table}")
    lowered = where.lower()
    if any(token in lowered for token in (";", "--", "tenant_id")):
        raise ValueError("illegal predicate")
    sql = f"SELECT * FROM {table} WHERE tenant_id = ? AND ({where})"
    with _lock:
        cur = DB.execute(sql, (tenant_id, *params))
        columns = [column[0] for column in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]
