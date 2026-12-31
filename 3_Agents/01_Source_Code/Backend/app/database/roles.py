"""Least-privilege database user for the API (plan section 11: "app role can only INSERT" into the audit log).

    python -m app.database.roles        (run by the one-shot migrate service, as the database owner)

The API connects as APP_DB_USER (default takrar_app), which:
  * can read/insert/update/delete ordinary tables (tickets, sessions, queues ...),
  * can only SELECT + INSERT on audit_log, audit_checkpoints and grievance_status_history
    (no UPDATE, DELETE or TRUNCATE - on top of the append-only triggers),
  * cannot create, alter or drop anything, and cannot switch triggers off (not the owner, not a superuser).
Safe to run again: it only (re)creates the role, sets its password from the environment and re-applies grants.
"""
from __future__ import annotations

import asyncio
import os
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings

APPEND_ONLY = ("audit_log", "audit_checkpoints", "grievance_status_history")  # fixed names, never input
_SAFE = re.compile(r"[a-z_][a-z0-9_]{2,40}")


async def apply() -> None:
    user = os.environ.get("APP_DB_USER", "takrar_app")
    password = os.environ.get("APP_DB_PASSWORD", "")
    if not _SAFE.fullmatch(user):
        raise SystemExit("APP_DB_USER must be a simple lowercase name")
    if len(password) < 20:
        raise SystemExit("APP_DB_PASSWORD missing or too short (generate secrets first)")
    engine = create_async_engine(get_settings().database_url)
    async with engine.begin() as conn:
        exists = await conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :u"), {"u": user})
        # Role/database names cannot be bound parameters in DDL. So every name is (1) checked against a
        # strict pattern and (2) quoted by Postgres itself (quote_ident / quote_literal). Nothing here ever
        # comes from a request: only the environment and Postgres' own current_user / current_database().
        q = (await conn.execute(text(
            "SELECT quote_ident(:u), quote_literal(:p), quote_ident(current_user), quote_ident(current_database()), "
            "current_user, current_database()"), {"u": user, "p": password})).one()
        q_user, q_pw, q_owner, q_db, owner, db = q
        if not (_SAFE.fullmatch(owner) and _SAFE.fullmatch(db)):
            raise SystemExit("unexpected database owner/name; refusing to build grants")
        verb = "ALTER" if exists else "CREATE"
        statements = [
            f"{verb} ROLE {q_user} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {q_pw}",
            f"GRANT CONNECT ON DATABASE {q_db} TO {q_user}",
            f"GRANT USAGE ON SCHEMA public TO {q_user}",
            f"REVOKE CREATE ON SCHEMA public FROM {q_user}",
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {q_user}",
            f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {q_user}",
            *(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM {q_user}" for table in APPEND_ONLY),
            f"REVOKE TRUNCATE ON ALL TABLES IN SCHEMA public FROM {q_user}",
            # tables created later by the owner (new migrations, LangGraph setup) get the same rights
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {q_owner} IN SCHEMA public "
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {q_user}",
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {q_owner} IN SCHEMA public "
            f"GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {q_user}",
        ]
        for stmt in statements:
            # names validated + quoted above; DDL has no bind parameters
            await conn.execute(text(stmt))  # nosemgrep  (reviewed: avoid-sqlalchemy-text)
    await engine.dispose()
    print(f"database user {user}: least-privilege grants applied (append-only: {', '.join(APPEND_ONLY)})")


if __name__ == "__main__":
    asyncio.run(apply())
