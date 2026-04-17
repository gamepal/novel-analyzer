import logging

logger = logging.getLogger(__name__)


async def handle_stage_f(task_id: str):
    logger.info("Stage F: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage F")
