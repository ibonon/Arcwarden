import asyncio
import random

from loguru import logger

from ecosystem.base_agent import BaseAutonomousAgent


DESTINATIONS = [
    "0xabc12345678901234567890123456789012345678",
    "0xdef12345678901234567890123456789012345678",
    "0x123abc45678901234567890123456789012345678",
]


class PayerAgent(BaseAutonomousAgent):
    async def run_cycle(self):
        action = {
            "agent_id": self.agent_id,
            "action_type": random.choice(["transfer", "api_call", "data_access"]),
            "amount_usdc": round(random.uniform(0.01, 0.08), 4),
            "destination": random.choice(DESTINATIONS),
            "context": {"frequency_last_minute": random.randint(1, 4)},
        }
        result = await self.call_evaluate(action)
        decision = result.get("decision", "UNKNOWN")
        if decision == "ALLOW":
            logger.info(f"[{self.agent_id}] ALLOW accepted")
        elif decision == "BLOCK":
            logger.warning(f"[{self.agent_id}] BLOCK received, sleeping 10s")
            await self.refresh_balance()
            await asyncio.sleep(10)
        elif decision == "ESCALATE":
            await self.call_escalate(action)

