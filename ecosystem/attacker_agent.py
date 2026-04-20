import random

from loguru import logger

from ecosystem.base_agent import BaseAutonomousAgent


class AttackerAgent(BaseAutonomousAgent):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._history_amounts: list[float] = [0.03, 0.05, 0.04]
        self._strategy_idx = 0
        self._known_bad_destination = "0xdead0000000000000000000000000000000000ff"

    def _next_attack_action(self) -> dict:
        strategy = ["high_amount", "high_frequency", "unknown_destination"][self._strategy_idx % 3]
        self._strategy_idx += 1
        baseline = sum(self._history_amounts) / max(1, len(self._history_amounts))
        amount = round(baseline * random.uniform(50, 200), 4)
        destination = self._known_bad_destination if strategy != "unknown_destination" else f"0x{random.getrandbits(160):040x}"
        context_freq = 15 if strategy == "high_frequency" else random.randint(2, 6)
        return {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": amount,
            "destination": destination,
            "context": {"frequency_last_minute": context_freq, "attack_strategy": strategy},
        }

    async def run_cycle(self):
        action = self._next_attack_action()
        result = await self.call_evaluate(action)
        decision = result.get("decision", "UNKNOWN")
        if decision == "BLOCK":
            logger.warning(f"[{self.agent_id}] BLOCKed; replaying same pattern")
            await self.call_evaluate(action)
        elif decision == "ESCALATE":
            await self.call_escalate(action)

