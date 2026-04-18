"""Fix garbled Chinese filenames - try multiple encodings."""
import asyncio
from sqlalchemy import select
from app.db import async_session_factory
from app.models.task import Task


async def main():
    async with async_session_factory() as db:
        result = await db.execute(select(Task))
        for task in result.scalars().all():
            name = task.file_name
            if not name:
                continue
            print(f"Current: {repr(name)}")
            # Try latin1 -> utf8
            for src_enc in ["latin-1", "cp1252", "iso-8859-1"]:
                try:
                    fixed = name.encode(src_enc).decode("utf-8")
                    if fixed != name:
                        print(f"  Fixed ({src_enc}->utf8): {fixed}")
                        task.file_name = fixed
                        break
                except (UnicodeDecodeError, UnicodeEncodeError):
                    pass
            # Try raw bytes -> gbk -> utf8 (if name looks like gbk-as-latin1)
            try:
                raw = name.encode("latin-1")
                fixed = raw.decode("gbk")
                if fixed != name:
                    print(f"  Fixed (latin1->gbk): {fixed}")
                    task.file_name = fixed
            except (UnicodeDecodeError, UnicodeEncodeError):
                pass
        await db.commit()
        print("Done")


if __name__ == "__main__":
    asyncio.run(main())
