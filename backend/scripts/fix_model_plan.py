"""Fix model plan: update deprecated gemini-2.0-flash to gemini-2.5-flash."""
import asyncio
from sqlalchemy import update
from app.db import async_session_factory
from app.models.model_plan import ModelPlan


async def main():
    async with async_session_factory() as db:
        result = await db.execute(
            update(ModelPlan)
            .where(ModelPlan.stage_b_fallback == "gemini-2.0-flash")
            .values(
                stage_b_fallback="gemini-2.5-flash",
                stage_cd_fallback="gemini-2.5-flash",
                stage_e_fallback="gemini-2.5-flash",
            )
        )
        await db.commit()
        print(f"Updated {result.rowcount} model plan(s): gemini-2.0-flash -> gemini-2.5-flash")


if __name__ == "__main__":
    asyncio.run(main())
