"""Check recent task status."""
import asyncio
from sqlalchemy import select
from app.db import async_session_factory
from app.models.task import Task


async def main():
    async with async_session_factory() as db:
        result = await db.execute(select(Task).order_by(Task.created_at.desc()).limit(5))
        for t in result.scalars().all():
            print(f"id={t.id} status={t.status} file={t.file_name} run={t.run_no}")


if __name__ == "__main__":
    asyncio.run(main())
