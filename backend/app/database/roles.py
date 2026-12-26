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

APPEND_ONLY = ("audit_log", "audit_checkpoints", "grievance_status_history")


async def apply() -> None:
    user = os.environ.get("APP_DB_USER", "takrar_app")
    password = os.environ.get("APP_DB_PASSWORD", "")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{2,40}", user):
        raise SystemExit("APP_DB_USER must be a simple lowercase name")
    if len(password) < 20:
        raise SystemExit("APP_DB_PASSWORD missing or too short (generate secrets first)")
    engine = create_async_engine(get_settings().database_url)
    async with engine.begin() as conn:
        owner = await conn.scalar(text("SELECT current_user"))
        exists = await conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :u"), {"u": user})
        # identifiers cannot be bound parameters; `user` is validated above, the password is quoted by Postgres
        quoted_pw = await conn.scalar(text("SELECT quote_literal(:p)"), {"p": password})
        verb = "ALTER" if exists else "CREATE"
        await conn.execute(text(f"{verb} ROLE {user} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                                f"NOREPLICATION NOBYPASSRLS PASSWORD {quoted_pw}"))
        db = await conn.scalar(text("SELECT current_database()"))
        await conn.execute(text(f'GRANT CONNECT ON DATABASE "{db}" TO {user}'))
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {user}"))
        await conn.execute(text(f"REVOKE CREATE ON SCHEMA public FROM {user}"))
        await conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {user}"))
        await conn.execute(text(f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {user}"))
        for table in APPEND_ONLY:
            await conn.execute(text(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM {user}"))
        await conn.execute(text(f"REVOKE TRUNCATE ON ALL TABLES IN SCHEMA public FROM {user}"))
        # tables created later by the owner (new migrations, LangGraph setup) get the same rights
        await conn.execute(text(f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public "
                                f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {user}"))
        await conn.execute(text(f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA public "
                                f"GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {user}"))
    await engine.dispose()
    print(f"database user {user}: least-privilege grants applied (append-only: {', '.join(APPEND_ONLY)})")


if __name__ == "__main__":
    asyncio.run(apply())
