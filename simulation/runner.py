"""
Legacy runner kept for API compatibility.
Starts the real ecosystem orchestrator.
"""
import asyncio
from loguru import logger
from ecosystem.orchestrator import ecosystem_orchestrator


async def run_simulation():
    """Bridge to autonomous ecosystem startup."""
    await ecosystem_orchestrator.start()
    logger.info("[SIM] ecosystem already runs in continuous autonomous mode")
    await asyncio.sleep(0)


if __name__ == "__main__":
    asyncio.run(run_simulation())
