import asyncio
import json

from loguru import logger

from config import settings
from modules.memory import memory

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


class PolicyBrain:
    def __init__(self):
        self.allow_threshold = settings.risk_allow_threshold
        self.block_threshold = settings.risk_block_threshold
        self._lock = asyncio.Lock()

    async def initialize(self):
        latest = await memory.get_latest_policy_update()
        if latest:
            self.allow_threshold = float(latest.get("allow_threshold", self.allow_threshold))
            self.block_threshold = float(latest.get("block_threshold", self.block_threshold))
            logger.info(
                f"[POLICY_BRAIN] loaded adaptive thresholds allow<{self.allow_threshold:.3f} block>={self.block_threshold:.3f}"
            )

    async def get_thresholds(self) -> tuple[float, float]:
        async with self._lock:
            return self.allow_threshold, self.block_threshold

    async def _fallback_adjustment(self, episodes: list[dict]) -> tuple[float, float, str]:
        allow_th, block_th = await self.get_thresholds()
        risky_allow = sum(1 for e in episodes if e["decision"] == "ALLOW" and float(e["risk_score"]) >= block_th)
        safe_block = sum(1 for e in episodes if e["decision"] == "BLOCK" and float(e["risk_score"]) < allow_th)
        if risky_allow > safe_block and risky_allow > 2:
            allow_th = max(0.2, allow_th - 0.02)
            block_th = max(allow_th + 0.1, block_th - 0.01)
            return allow_th, block_th, "tightened after risky ALLOW streak"
        if safe_block > risky_allow and safe_block > 2:
            allow_th = min(0.45, allow_th + 0.01)
            block_th = min(0.8, block_th + 0.01)
            return allow_th, block_th, "relaxed after excessive safe BLOCKs"
        return allow_th, block_th, "no significant drift detected"

    async def self_critique(self):
        episodes = await memory.get_recent_episodes(300)
        if len(episodes) < 20:
            return
        allow_th, block_th = await self.get_thresholds()
        new_allow, new_block, rationale = allow_th, block_th, "unchanged"

        if ANTHROPIC_AVAILABLE and settings.anthropic_api_key != "demo_key":
            prompt = {
                "current_allow_threshold": allow_th,
                "current_block_threshold": block_th,
                "episodes": episodes[:120],
                "constraints": {
                    "allow_range": [0.20, 0.50],
                    "block_range": [0.50, 0.90],
                    "gap_min": 0.10,
                },
            }
            system = (
                "You are ArcWarden self-critique engine. Return only JSON: "
                '{"allow_threshold":0.35,"block_threshold":0.65,"rationale":"short"}'
            )
            try:
                async with asyncio.timeout(4.0):
                    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
                    msg = await client.messages.create(
                        model=settings.decision_ai_model,
                        max_tokens=150,
                        system=system,
                        messages=[{"role": "user", "content": json.dumps(prompt)}],
                    )
                data = json.loads(msg.content[0].text.strip())
                new_allow = float(data.get("allow_threshold", allow_th))
                new_block = float(data.get("block_threshold", block_th))
                rationale = str(data.get("rationale", "ai_update"))
            except Exception as exc:
                logger.warning(f"[POLICY_BRAIN] AI critique fallback: {exc}")
                new_allow, new_block, rationale = await self._fallback_adjustment(episodes)
        else:
            new_allow, new_block, rationale = await self._fallback_adjustment(episodes)

        new_allow = min(0.50, max(0.20, new_allow))
        new_block = min(0.90, max(new_allow + 0.10, new_block))
        changed = abs(new_allow - allow_th) >= 0.001 or abs(new_block - block_th) >= 0.001
        if not changed:
            await memory.record_policy_update(
                allow_th,
                block_th,
                f"observation_only:{rationale}",
                source="self_critique_observe",
            )
            return

        async with self._lock:
            self.allow_threshold = new_allow
            self.block_threshold = new_block
        await memory.record_policy_update(new_allow, new_block, rationale, source="self_critique")
        logger.info(
            f"[POLICY_BRAIN] thresholds updated allow<{new_allow:.3f} block>={new_block:.3f} reason={rationale}"
        )


policy_brain = PolicyBrain()

