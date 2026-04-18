"""Re-publish stage F for the smoke test task."""
import asyncio
from app.config import settings
from app.infra.redis_client import RedisClient

TASK_ID = "3bb62dd1-4bed-48c7-86d3-c2eb8cb073f7"


async def main():
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, TASK_ID, "F")
    await redis.close()
    print(f"Published stage F for {TASK_ID}")


if __name__ == "__main__":
    asyncio.run(main())
