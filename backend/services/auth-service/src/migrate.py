import asyncio
from pathlib import Path

import asyncpg

from src.core.config import settings


async def main():
    password = Path('/run/secrets/auth_app_password').read_text().strip()
    if len(password) < 32:
        raise RuntimeError('The auth application database password must contain at least 32 characters.')
    connection = await asyncpg.connect(
        host=settings.postgres_host, port=settings.postgres_port,
        user=settings.postgres_user, password=settings.postgres_password,
        database=settings.postgres_db,
    )
    try:
        await connection.execute('SELECT pg_advisory_lock(428001)')
        async with connection.transaction():
            if not await connection.fetchval("SELECT 1 FROM pg_roles WHERE rolname = 'auth_app'"):
                await connection.execute('CREATE ROLE auth_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS')
            owner = await connection.fetchval("SELECT count(*) FROM pg_class WHERE relowner = (SELECT oid FROM pg_roles WHERE rolname = 'auth_app')")
            memberships = await connection.fetchval("SELECT count(*) FROM pg_auth_members WHERE member = (SELECT oid FROM pg_roles WHERE rolname = 'auth_app')")
            schema_owner = await connection.fetchval("SELECT count(*) FROM pg_namespace WHERE nspowner = (SELECT oid FROM pg_roles WHERE rolname = 'auth_app')")
            database_owner = await connection.fetchval("SELECT count(*) FROM pg_database WHERE datdba = (SELECT oid FROM pg_roles WHERE rolname = 'auth_app')")
            if owner or memberships or schema_owner or database_owner:
                raise RuntimeError('auth_app must not own database objects or inherit other roles.')
            statement = await connection.fetchval(
                "SELECT format('ALTER ROLE auth_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %L', $1::text)", password,
            )
            await connection.execute(statement)
        process = await asyncio.create_subprocess_exec('alembic', 'upgrade', 'head')
        if await process.wait():
            raise RuntimeError('Auth database migration failed.')
        async with connection.transaction():
            await connection.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
            await connection.execute('REVOKE ALL ON SCHEMA public FROM auth_app')
            await connection.execute('GRANT USAGE ON SCHEMA public TO auth_app')
            await connection.execute('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM auth_app')
            await connection.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO auth_app')
            await connection.execute('REVOKE ALL ON TABLE public.alembic_version FROM auth_app')
            await connection.execute('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM auth_app')
            await connection.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO auth_app')
            await connection.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO auth_app')
            await connection.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO auth_app')
            database = '"' + settings.postgres_db.replace('"', '""') + '"'
            await connection.execute(f'REVOKE TEMPORARY ON DATABASE {database} FROM PUBLIC')
            await connection.execute(f'REVOKE ALL ON DATABASE {database} FROM auth_app')
            await connection.execute(f'GRANT CONNECT ON DATABASE {database} TO auth_app')
        print('Auth migrations complete; auth_app has application data permissions only.')
    finally:
        await connection.close()


if __name__ == '__main__':
    asyncio.run(main())
