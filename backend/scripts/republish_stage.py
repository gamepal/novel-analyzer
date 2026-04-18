"""Re-publish a stage message for a stuck task."""
import asyncio
from app.config import settings
from app.infra.redis_client import RedisClient

TASK_ID = "3925c966-7dc9-4796-9a52-695286c0aa10"
STAGE = "E"


async def main():
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, TASK_ID, STAGE)
    await redis.close()
    print(f"Published stage {STAGE} for task {TASK_ID}")


if __name__ == "__main__":
    asyncio.run(main())
