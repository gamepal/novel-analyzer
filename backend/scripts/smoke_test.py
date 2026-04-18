"""Smoke test: upload novel, wait for completion, save output TXT."""
import asyncio
import hashlib
import os
import re
import sys
import uuid

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus, Tier
from app.models.model_plan import ModelPlan
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.user import User
from app.services.preprocessor import detect_and_decode, preprocess_text, count_words
from app.services.assembler import assemble_outline

FILE_PATH = "/app/uploads/我跟病娇霸总提分手后.txt"
OUTPUT_DIR = "/app/output"
CHAPTER_PATTERN = re.compile(r"第[一二三四五六七八九十百千\d]+章")
POLL_INTERVAL = 15  # seconds


async def main():
    # --- 1. Read and preprocess ---
    print(f"[1/5] Reading {FILE_PATH} ...")
    with open(FILE_PATH, "rb") as f:
        data = f.read()
    text = detect_and_decode(data)
    text = preprocess_text(text)

    word_count = count_words(text)
    file_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    tier = Tier.SHORT if word_count <= 50_000 else Tier.STANDARD
    chapters = CHAPTER_PATTERN.findall(text)
    original_chapter_count = len(set(chapters)) if chapters else 0

    print(f"    Words: {word_count}, Tier: {tier.value}, Chapters: {original_chapter_count}")

    # --- 2. Create task ---
    print("[2/5] Creating task ...")
    async with async_session_factory() as db:
        user = (await db.execute(select(User).limit(1))).scalar_one()
        plan = (await db.execute(
            select(ModelPlan).where(ModelPlan.is_active == True).limit(1)
        )).scalar_one()

        task_id = uuid.uuid4()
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

    print(f"    Task ID: {task_id}")

    # --- 3. Publish to pipeline ---
    print("[3/5] Publishing to pipeline ...")
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, str(task_id), "B")
    await redis.close()

    # --- 4. Poll until terminal status ---
    print("[4/5] Waiting for pipeline to complete ...")
    terminal_statuses = {
        TaskStatus.DONE, TaskStatus.DONE_DEGRADED,
        TaskStatus.FAILED, TaskStatus.OVERLIMIT, TaskStatus.QUALITY_ERROR,
    }

    while True:
        await asyncio.sleep(POLL_INTERVAL)
        async with async_session_factory() as db:
            result = await db.execute(select(Task).where(Task.id == task_id))
            task = result.scalar_one()
            status = task.status
            if isinstance(status, str):
                status = TaskStatus(status)
            print(f"    Status: {status.value} | E-group: {task.e_group_done}/2")
            if status in terminal_statuses:
                break

    # --- 5. Generate output ---
    print(f"[5/5] Final status: {status.value}")

    if status in (TaskStatus.DONE, TaskStatus.DONE_DEGRADED):
        async with async_session_factory() as db:
            # Load analysis
            ta = (await db.execute(
                select(TaskAnalysis).where(TaskAnalysis.task_id == task_id)
            )).scalar_one_or_none()

            analysis = {
                "style_analysis": ta.style_analysis if ta else None,
                "story_framework": ta.story_framework if ta else None,
                "char_network": ta.char_network if ta else None,
                "world_settings": ta.world_settings if ta else None,
                "main_plots": ta.main_plots if ta else None,
                "stage_division": ta.stage_division if ta else None,
            }

            # Load chapters
            cv_result = await db.execute(
                select(ChapterVersion)
                .where(ChapterVersion.task_id == task_id, ChapterVersion.is_active == True)
                .order_by(ChapterVersion.chapter)
            )
            active = cv_result.scalars().all()

            bs_result = await db.execute(
                select(BeatSheet).where(BeatSheet.task_id == task_id)
            )
            bs_map = {bs.chapter: bs for bs in bs_result.scalars().all()}

            chapters_data = []
            for cv in active:
                bs = bs_map.get(cv.chapter)
                chapters_data.append({
                    "chapter": cv.chapter,
                    "title": bs.title if bs else "",
                    "content": cv.content or "(分析未生成)",
                })

            task_info = {
                "file_name": "我跟病娇霸总提分手后.txt",
                "word_count": word_count,
                "original_chapter_count": original_chapter_count,
            }

            txt = assemble_outline(task_info, analysis, chapters_data)

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        output_path = os.path.join(OUTPUT_DIR, "我跟病娇霸总提分手后_outline.txt")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"    Output saved to: {output_path}")
        print(f"    Chapters: {len(chapters_data)}")
        print(f"    Output size: {len(txt)} chars")
    else:
        print(f"    Pipeline failed with status: {status.value}, no output generated.")
        sys.exit(1)

    print("\nSmoke test PASSED!")


if __name__ == "__main__":
    asyncio.run(main())
