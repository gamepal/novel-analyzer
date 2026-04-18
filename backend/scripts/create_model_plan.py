"""Create a default model plan."""
import asyncio
from app.db import async_session_factory
from app.models.model_plan import ModelPlan


async def main():
    async with async_session_factory() as db:
        plan = ModelPlan(
            plan_name="Default Plan",
            stage_b_primary="moonshot-v1-128k",
            stage_b_fallback="gemini-2.0-flash",
            stage_cd_primary="claude-sonnet-4-20250514",
            stage_cd_fallback="gemini-2.0-flash",
            stage_e_primary="moonshot-v1-128k",
            stage_e_fallback="gemini-2.0-flash",
            is_active=True,
        )
        db.add(plan)
        await db.commit()
        print(f"Model plan created: {plan.plan_name} (id={plan.id})")


if __name__ == "__main__":
    asyncio.run(main())
