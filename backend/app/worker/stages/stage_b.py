import logging

logger = logging.getLogger(__name__)


async def handle_stage_b(task_id: str):
    logger.info("Stage B: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage B")
