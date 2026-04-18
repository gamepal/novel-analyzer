"""Restart task 3925c966 from scratch."""
import asyncio
from sqlalchemy import select, delete
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.config import settings
from app.models.task import Task
from app.models.node_card import NodeCard
from app.models.global_constant import GlobalConstant
from app.models.task_analysis import TaskAnalysis
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus

TASK_ID = "3925c966-7dc9-4796-9a52-695286c0aa10"


async def main():
    async with async_session_factory() as db:
        result = await db.execute(select(Task).where(Task.id == TASK_ID))
        task = result.scalar_one()
        task.run_no += 1
        task.status = TaskStatus.UPLOADED
        task.completed_at = None
        task.e_group_done = 0
        await db.commit()

        await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == TASK_ID))
        await db.execute(delete(BeatSheet).where(BeatSheet.task_id == TASK_ID))
        await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == TASK_ID))
        await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == TASK_ID))
        await db.execute(delete(NodeCard).where(NodeCard.task_id == TASK_ID))
        await db.commit()

        redis = RedisClient(settings.redis_url)
        await redis.connect()
        await redis.publish_stage(settings.stream_name, TASK_ID, "B")
        await redis.close()
        print(f"Task {TASK_ID} restarted (run_no={task.run_no})")


if __name__ == "__main__":
    asyncio.run(main())
