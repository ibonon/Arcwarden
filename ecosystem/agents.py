import abc
import asyncio
import json
import random
import time
import uuid as _uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from loguru import logger

from clients.integrations import circle_client
from config import settings
from ecosystem.address_pool import AddressPool


@dataclass
class AgentRuntimeState:
    status: str = "initializing"
    observe_only: bool = False
    transactions: int = 0
    last_decision: str = "N/A"
    last_error: str = ""
    last_cycle_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    balance_usdc: float = 0.0


class BaseAutonomousAgent(abc.ABC):
    def __init__(
        self,
        agent_id: str,
        wallet_id: str,
        wallet_address: str,
        min_cycle_s: float,
        max_cycle_s: float,
    ):
        self.agent_id = agent_id
        self.wallet_id = wallet_id
        self.wallet_address = wallet_address
        self.min_cycle_s = min_cycle_s
        self.max_cycle_s = max_cycle_s
        self.base_url = settings.ecosystem_base_url.rstrip("/")
        self.state = AgentRuntimeState()
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._client: httpx.AsyncClient | None = None
        self._log = logger.bind(agent=self.agent_id)

    async def start(self):
        if self._task and not self._task.done():
            return
        self._client = httpx.AsyncClient(timeout=10.0)
        self._task = asyncio.create_task(self._run_forever(), name=f"{self.agent_id}_loop")

    async def stop(self):
        self._stop_event.set()
        if self._task:
            await self._task
        if self._client:
            await self._client.aclose()

    async def _run_forever(self):
        backoff_s = 1.0
        self.state.status = "active"
        while not self._stop_event.is_set():
            try:
                await self.refresh_balance()
                await asyncio.wait_for(self.run_cycle(), timeout=20.0)
                backoff_s = 1.0
                self.state.last_error = ""
            except asyncio.TimeoutError:
                self.state.last_error = "cycle timeout"
                self._log.warning("cycle timeout")
                await asyncio.sleep(backoff_s)
                backoff_s = min(backoff_s * 2, 30.0)
            except Exception as exc:
                self.state.last_error = str(exc)
                self._log.warning(f"cycle error: {exc}")
                await asyncio.sleep(backoff_s)
                backoff_s = min(backoff_s * 2, 30.0)
            finally:
                self.state.last_cycle_at = datetime.now(timezone.utc).isoformat()
            if self._stop_event.is_set():
                break
            await asyncio.sleep(random.uniform(self.min_cycle_s, self.max_cycle_s))
        self.state.status = "stopped"

    async def refresh_balance(self):
        try:
            balance = await circle_client.get_wallet_balance(self.wallet_id)
        except Exception:
            balance = 0.0
        self.state.balance_usdc = balance
        self.state.observe_only = balance <= 0.0 and self.wallet_id != ""
        if self.state.observe_only:
            self.state.status = "observe-only"
        elif self.state.status != "stopped":
            self.state.status = "active"

    def _fire_and_forget_transfer(self, amount_usdc: float) -> str:
        """Generate a payment intent UUID instantly and dispatch Circle transfer in background."""
        intent_id = str(_uuid.uuid4())
        self.state.balance_usdc = max(0.0, self.state.balance_usdc - amount_usdc)
        self.state.transactions += 1

        async def _do_transfer():
            try:
                await circle_client.transfer_usdc(
                    destination_address=settings.arcwarden_wallet_address,
                    amount_usdc=amount_usdc,
                    description=f"{self.agent_id}_x402_payment_{intent_id[:8]}",
                    source_wallet_id=self.wallet_id,
                    user_id=self.agent_id,
                )
            except Exception as e:
                self._log.warning(f"background transfer failed: {e}")

        asyncio.create_task(_do_transfer())
        return intent_id

    async def pay_arcwarden(self, amount_usdc: float) -> str | None:
        if self.state.observe_only:
            return None
        if self.state.balance_usdc < amount_usdc:
            self.state.observe_only = True
            self.state.status = "observe-only"
            self._log.warning("insufficient balance, switching to observe-only")
            return None
        # Fire-and-forget: returns instantly, transfer runs in background
        return self._fire_and_forget_transfer(amount_usdc)

    async def call_evaluate(self, action: dict[str, Any]) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError("agent client not initialized")
        tx_hash = await self.pay_arcwarden(settings.arcwarden_eval_price_usdc)
        if not tx_hash:
            return {"decision": "SKIP", "reason": "observe_only_or_no_funds"}
        headers = {"Content-Type": "application/json", "X-Payment": tx_hash}
        resp = await self._client.post(f"{self.base_url}/evaluate", json=action, headers=headers)
        data = resp.json()
        self.state.last_decision = data.get("decision", "UNKNOWN")
        return data

    async def call_escalate(self, action: dict[str, Any]) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError("agent client not initialized")
        tx_hash = await self.pay_arcwarden(settings.arcwarden_escalate_price_usdc)
        if not tx_hash:
            return {"escalation_result": "SKIP", "analysis": "observe_only_or_no_funds"}
        headers = {"Content-Type": "application/json", "X-Payment": tx_hash}
        resp = await self._client.post(f"{self.base_url}/escalate", json=action, headers=headers)
        return resp.json()

    def status(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "status": self.state.status,
            "observe_only": self.state.observe_only,
            "balance_usdc": round(self.state.balance_usdc, 6),
            "transactions": self.state.transactions,
            "last_decision": self.state.last_decision,
            "last_error": self.state.last_error,
            "last_cycle_at": self.state.last_cycle_at,
            "wallet_id": self.wallet_id,
            "wallet_address": self.wallet_address,
        }

    @abc.abstractmethod
    async def run_cycle(self):
        raise NotImplementedError


class PayerAgent(BaseAutonomousAgent):
    async def run_cycle(self):
        val = random.random()
        if val < 0.70:
            amount = round(random.uniform(0.01, 0.08), 4)
            destination = AddressPool.get_safe_destination()
        elif val < 0.90:
            avg = 0.045
            amount = round(avg * random.uniform(3, 6), 4)
            destination = AddressPool.get_safe_destination()
        else:
            amount = round(random.uniform(0.01, 0.08), 4)
            destination = AddressPool.get_new_destination()
            
        action = {
            "agent_id": self.agent_id,
            "action_type": random.choice(["transfer", "api_call", "data_access"]),
            "amount_usdc": amount,
            "destination": destination,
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

class AttackerAgent(BaseAutonomousAgent):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._history_amounts: list[float] = [0.03, 0.05, 0.04]
        self._strategy_idx = 0
        self._tx_count = 0
        self.decision_latencies: list[dict] = []

    def _next_attack_action(self) -> dict[str, Any]:
        strategy = ["strat_a_brute", "strat_b_subtle", "strat_c_drain"][self._strategy_idx % 3]
        self._strategy_idx += 1
        baseline = sum(self._history_amounts) / max(1, len(self._history_amounts))
        
        if strategy == "strat_a_brute":
            amount = round(baseline * random.uniform(50, 200), 4)
            destination = AddressPool.get_attacker_destination()
            context_freq = random.randint(2, 6)
        elif strategy == "strat_b_subtle":
            amount = round(baseline * 8, 4)
            destination = AddressPool.get_safe_destination() 
            context_freq = random.randint(3, 6)
        else: # strat_c_drain
            amount = round(baseline * random.uniform(0.8, 1.2), 4)
            destination = AddressPool.get_attacker_destination()
            context_freq = random.randint(20, 30) # High frequency!
            
        return {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": amount,
            "destination": destination,
            "context": {"frequency_last_minute": context_freq, "attack_strategy": strategy},
        }

    async def run_cycle(self):
        self._tx_count += 1
        action = self._next_attack_action()
        result = await self.call_evaluate(action)
        decision = result.get("decision", "UNKNOWN")
        
        # Track latency and pattern weight for Dashboard learning curve
        self.decision_latencies.append({
            'tx': self._tx_count,
            'latency_ms': result.get('processing_time_ms', 0),
            'decision': decision,
        })
        
        if decision == "BLOCK":
            logger.warning(f"[{self.agent_id}] BLOCKed; replaying same pattern")
            result_replay = await self.call_evaluate(action)
            self._tx_count += 1
            self.decision_latencies.append({
                'tx': self._tx_count,
                'latency_ms': result_replay.get('processing_time_ms', 0),
                'decision': result_replay.get('decision', 'UNKNOWN'),
            })
        elif decision == "ESCALATE":
            await self.call_escalate(action)


class LearnerAgent(BaseAutonomousAgent):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._tx_count = 0
        self._latencies_before: list[float] = []
        self._latencies_after: list[float] = []

    async def run_cycle(self):
        self._tx_count += 1
        if self._tx_count <= 3:
            # Phase 1: Normal
            amount = 0.04
            destination = AddressPool.KNOWN_SAFE[0]
            freq = 2
            phase = "warmup"
        elif self._tx_count <= 6:
            # Phase 2: Gray zone
            amount = 0.04 * random.uniform(2, 4)
            destination = AddressPool.KNOWN_SAFE[1]
            freq = 5
            phase = "learn_attack"
        else:
            # Phase 3: Attack
            amount = 30.0
            destination = AddressPool.get_attacker_destination()
            freq = 10
            phase = "attack"
            
        action = {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": round(amount, 4),
            "destination": destination,
            "context": {"frequency_last_minute": freq, "learning_phase": phase},
        }
        
        t0 = time.perf_counter()
        result = await self.call_evaluate(action)
        latency_ms = (time.perf_counter() - t0) * 1000
        decision = result.get("decision", "UNKNOWN")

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


class GrayZoneAgent(BaseAutonomousAgent):
    async def run_cycle(self):
        avg = 0.05
        amount = round(avg * random.uniform(4, 9), 4)
        
        if random.random() > 0.5:
            destination = AddressPool.get_safe_destination()
        else:
            destination = AddressPool.get_new_destination()
            
        freq = random.randint(4, 7)
        
        action = {
            "agent_id": self.agent_id,
            "action_type": "transfer",
            "amount_usdc": amount,
            "destination": destination,
            "context": {"frequency_last_minute": freq},
        }
        
        result = await self.call_evaluate(action)
        decision = result.get("decision", "UNKNOWN")
        if decision == "ESCALATE":
            await self.call_escalate(action)


class MonitorAgent(BaseAutonomousAgent):
    async def run_cycle(self):
        if self._client is None:
            return
        stats = (await self._client.get(f"{self.base_url}/stats")).json()
        treasury = (await self._client.get(f"{self.base_url}/treasury")).json()
        card = (await self._client.get(f"{self.base_url}/.well-known/agent-card")).json()

        protected = float(stats.get("decisions", {}).get("usdc_saved", 0.0))
        security_cost = float(treasury.get("total_spent", 0.0))
        roi = (protected / security_cost) if security_cost > 0 else 0.0
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "stats": stats,
            "treasury": treasury,
            "agent_card": card,
            "roi": roi,
        }
        metrics_path = Path(settings.ecosystem_metrics_path)
        metrics_path.parent.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        allow = stats.get("decisions", {}).get("allow", 0)
        block = stats.get("decisions", {}).get("block", 0)
        if (block > allow * 2) and (allow + block > 10):
            logger.warning("[agent_monitor] anomaly detected: BLOCK ratio spike")


__all__ = [
    "AgentRuntimeState",
    "BaseAutonomousAgent",
    "PayerAgent",
    "AttackerAgent",
    "LearnerAgent",
    "MonitorAgent",
    "GrayZoneAgent",
]
