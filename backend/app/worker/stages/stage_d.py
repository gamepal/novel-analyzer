import logging

logger = logging.getLogger(__name__)


async def handle_stage_d(task_id: str):
    logger.info("Stage D: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage D")
