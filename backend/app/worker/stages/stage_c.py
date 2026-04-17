import logging

logger = logging.getLogger(__name__)


async def handle_stage_c(task_id: str):
    logger.info("Stage C: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage C")
