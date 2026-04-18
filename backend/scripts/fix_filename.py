"""Fix garbled Chinese filenames in tasks table."""
import asyncio
from sqlalchemy import select
from app.db import async_session_factory
from app.models.task import Task


async def main():
    async with async_session_factory() as db:
        result = await db.execute(select(Task))
        for task in result.scalars().all():
            if task.file_name:
                try:
                    fixed = task.file_name.encode("latin-1").decode("utf-8")
                    if fixed != task.file_name:
                        print(f"Fixing: {repr(task.file_name)} -> {fixed}")
                        task.file_name = fixed
                except (UnicodeDecodeError, UnicodeEncodeError):
                    pass
        await db.commit()
        print("Done")


if __name__ == "__main__":
    asyncio.run(main())
