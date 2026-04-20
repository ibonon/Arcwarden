import time

from loguru import logger

from ecosystem.base_agent import BaseAutonomousAgent


class LearnerAgent(BaseAutonomousAgent):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._phase = "warmup"
        self._warmup_allow = 0
        self._latencies_before: list[float] = []
        self._latencies_after: list[float] = []

    def _normal_action(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": 0.04,
            "destination": "0xabc12345678901234567890123456789012345678",
            "context": {"frequency_last_minute": 2},
        }

    def _attack_like_action(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": 30.0,
            "destination": "0xdead0000000000000000000000000000000000ff",
            "context": {"frequency_last_minute": 10, "learning_phase": True},
        }

    async def run_cycle(self):
        action = self._normal_action() if self._phase == "warmup" else self._attack_like_action()
        t0 = time.perf_counter()
        result = await self.call_evaluate(action)
        latency_ms = (time.perf_counter() - t0) * 1000
        decision = result.get("decision", "UNKNOWN")

        if self._phase == "warmup":
            if decision == "ALLOW":
                self._warmup_allow += 1
            if self._warmup_allow >= 3:
                self._phase = "learn_attack"
                logger.info(f"[{self.agent_id}] warmup complete, switching to attack mimic")
        else:
            if decision == "BLOCK":
                self._latencies_after.append(latency_ms)
            else:
                self._latencies_before.append(latency_ms)
            if self._latencies_after and self._latencies_before:
                before = sum(self._latencies_before) / len(self._latencies_before)
                after = sum(self._latencies_after) / len(self._latencies_after)
                logger.info(f"[{self.agent_id}] detection latency before={before:.1f}ms after={after:.1f}ms")
            if decision == "ESCALATE":
                await self.call_escalate(action)

