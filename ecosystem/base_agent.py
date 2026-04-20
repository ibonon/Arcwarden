import abc
import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx
from loguru import logger

from clients.circle_client import circle_client
from config import settings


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
        if not self.wallet_id:
            self.state.balance_usdc = 0.0
            self.state.observe_only = True
            self.state.status = "observe-only"
            return
        try:
            balance = await circle_client.get_wallet_balance(self.wallet_id)
        except Exception:
            balance = 0.0
        self.state.balance_usdc = balance
        self.state.observe_only = balance <= 0.0
        if self.state.observe_only:
            self.state.status = "observe-only"
        elif self.state.status != "stopped":
            self.state.status = "active"

    async def pay_arcwarden(self, amount_usdc: float) -> str | None:
        if self.state.observe_only:
            return None
        if self.state.balance_usdc < amount_usdc:
            self.state.observe_only = True
            self.state.status = "observe-only"
            self._log.warning("insufficient balance, switching to observe-only")
            return None
        transfer = await circle_client.transfer_usdc(
            destination_address=settings.arcwarden_wallet_address,
            amount_usdc=amount_usdc,
            description=f"{self.agent_id}_x402_payment",
            source_wallet_id=self.wallet_id,
            user_id=self.agent_id,
        )
        tx_hash = (
            transfer.get("txHash")
            or transfer.get("transactionHash")
            or transfer.get("id")
            or ""
        )
        if not tx_hash:
            return None
        self.state.transactions += 1
        self.state.balance_usdc = max(0.0, self.state.balance_usdc - amount_usdc)
        return tx_hash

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

