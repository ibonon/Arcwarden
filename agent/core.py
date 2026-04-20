"""
ArcWarden v3.0 — Agent Core
Autonomous 100ms asyncio loop — mode management, self-monitoring
"""
import asyncio
from loguru import logger
from modules.treasury import treasury
from agent.policy import AgentMode
from modules.memory import memory
from modules.policy_brain import policy_brain


class ArcWardenAgent:
    """
    Autonomous agent loop.
    Runs at 100ms cycles, manages its own operational mode based on treasury health.
    """

    def __init__(self):
        self.cycle: int = 0
        self.running: bool = False
        self._task: asyncio.Task | None = None

    @property
    def mode(self) -> AgentMode:
        try:
            return treasury.operating_mode
        except Exception:
            return AgentMode.EMERGENCY

    async def start(self):
        """Start the autonomous agent loop."""
        self.running = True
        self._task = asyncio.create_task(self.run(), name="arcwarden-core")
        logger.info("[AGENT] ArcWarden autonomous loop started (100ms cycles)")

    async def stop(self):
        """Gracefully stop the agent loop."""
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("[AGENT] ArcWarden loop stopped")

    async def run(self):
        """Main autonomous loop."""
        while self.running:
            try:
                # ── Every 3 seconds: sync treasury with Circle ───────────────
                if self.cycle % 30 == 0:
                    await treasury.sync_from_circle()

                # ── Every 60 seconds: consolidate memory patterns ────────────
                if self.cycle % 600 == 0 and self.cycle > 0:
                    await memory.consolidate_patterns()

                # ── Every 120 seconds: self-critique and policy tuning ───────
                if self.cycle % 1200 == 0 and self.cycle > 0:
                    await policy_brain.self_critique()

                # ── Every 10 seconds: log agent status ───────────────────────
                if self.cycle % 100 == 0:
                    mode = self.mode
                    bal = treasury.balance
                    profit = treasury.net_profit
                    stats = await memory.get_stats()
                    logger.info(
                        f"[AGENT] cycle={self.cycle} "
                        f"mode={mode.value} "
                        f"balance=${bal:.4f} "
                        f"profit=${profit:.4f} "
                        f"decisions={stats['total']}"
                    )

                    # Self-protection: switch to EMERGENCY if balance critical
                    if bal < 0.01:
                        logger.warning("[AGENT] 🚨 EMERGENCY — Treasury near-empty, entering self-protection")

            except Exception as e:
                logger.error(f"[AGENT] Unexpected error in cycle {self.cycle}: {e}")

            await asyncio.sleep(0.1)
            self.cycle += 1


agent = ArcWardenAgent()
