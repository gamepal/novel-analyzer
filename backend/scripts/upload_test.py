"""Upload a test novel via API."""
import asyncio
import hashlib
import os
import re
import uuid

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus, Tier
from app.models.model_plan import ModelPlan
from app.models.task import Task
from app.models.user import User

FILE_PATH = "/app/uploads/我跟病娇霸总提分手后.txt"
CHAPTER_PATTERN = re.compile(r"第[一二三四五六七八九十百千\d]+章")


async def main():
    with open(FILE_PATH, "rb") as f:
        data = f.read()

    # Detect encoding
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        import chardet
        enc = chardet.detect(data).get("encoding", "gbk")
        text = data.decode(enc)

    word_count = len(text)
    file_hash = hashlib.sha256(data).hexdigest()
    tier = Tier.SHORT if word_count <= 50_000 else Tier.STANDARD
    chapters = CHAPTER_PATTERN.findall(text)
    original_chapter_count = len(set(chapters)) if chapters else 0

    async with async_session_factory() as db:
        # Get user
        user_result = await db.execute(select(User).limit(1))
        user = user_result.scalar_one()

        # Get model plan
        plan_result = await db.execute(
            select(ModelPlan).where(ModelPlan.is_active == True).limit(1)
        )
        plan = plan_result.scalar_one()

        task_id = uuid.uuid4()

        # Save file as task_id.txt
        dest = os.path.join(settings.upload_dir, f"{task_id}.txt")
        with open(dest, "w", encoding="utf-8") as f:
            f.write(text)

        task = Task(
            id=task_id,
            file_hash=file_hash,
            file_name="我跟病娇霸总提分手后.txt",
            word_count=word_count,
            original_chapter_count=original_chapter_count,
            tier=tier,
            user_id=user.id,
            model_plan_id=plan.id,
            run_no=1,
            status=TaskStatus.UPLOADED,
            e_group_done=0,
        )
        db.add(task)
        await db.commit()

        print(f"Task created: id={task_id} words={word_count} tier={tier.value} chapters={original_chapter_count}")

    # Publish to pipeline
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, str(task_id), "B")
    await redis.close()
    print(f"Published stage B, monitor at http://localhost/tasks/{task_id}")


if __name__ == "__main__":
    asyncio.run(main())
