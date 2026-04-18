"""Check task ownership details."""
import asyncio
from sqlalchemy import select, text
from app.db import async_session_factory


async def main():
    async with async_session_factory() as db:
        result = await db.execute(text(
            "SELECT t.id, t.file_name, t.status, t.user_id, u.email "
            "FROM tasks t JOIN users u ON t.user_id = u.id "
            "ORDER BY t.created_at DESC LIMIT 5"
        ))
        for row in result.all():
            print(f"task={row[0]} file={row[1]} status={row[2]} user={row[3]} email={row[4]}")


if __name__ == "__main__":
    asyncio.run(main())
